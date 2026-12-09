/*
 * SurgGate-RT — Deterministic Surgical Robot Arm Virtual-Fixture Kernel
 *
 * Compiles from the EXACT SAME C source for:
 *   1. QNX Neutrino 8.0 (`qcc -Vgcc_ntox86_64`) -> attaches /dev/surggate/arm + SCHED_FIFO p62 + ClockCycles()
 *   2. Standard Linux (`gcc -O2`)               -> apples-to-apples real OS latency comparison
 *
 * Ingests real OpenIGTLink v2 TRANSFORM binary frames (106 bytes) over TCP,
 * computes 3-DOF surgical arm forward kinematics, runs a Kalman cardiac motion
 * predictor (30 ms lookahead), enforces a 3D signed-distance no-cut virtual
 * fixture (clearance >= 2.0 mm) around the pulsing coronary artery, and returns
 * exact observed latency (us), clearance (mm), and safety clamp status.
 */

#include <arpa/inet.h>
#include <errno.h>
#include <math.h>
#include <netinet/in.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#ifdef __QNXNTO__
#include <sys/dispatch.h>
#include <sys/iofunc.h>
#include <sys/neutrino.h>
#include <sys/syspage.h>
#include <sys/trace.h>
#define TARGET_OS_NAME "QNX 8.0"
#else
#define TARGET_OS_NAME "Linux"
#endif

#define IGTL_HEADER_SIZE 58
#define IGTL_BODY_SIZE   48
#define IGTL_FRAME_SIZE  (IGTL_HEADER_SIZE + IGTL_BODY_SIZE)

/* Surgical safety envelope */
#define VESSEL_RADIUS_MM    4.0
#define SAFETY_MARGIN_MM    2.0
#define MIN_CLEARANCE_MM    (VESSEL_RADIUS_MM + SAFETY_MARGIN_MM)

static inline uint64_t now_ns(void) {
#ifdef __QNXNTO__
    uint64_t cyc = ClockCycles();
    uint64_t cps = SYSPAGE_ENTRY(qtime)->cycles_per_sec;
    return (uint64_t)(((double)cyc * 1e9) / (double)cps);
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
#endif
}

static float be_float(const uint8_t *p) {
    uint32_t u = ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
    float f;
    memcpy(&f, &u, sizeof(f));
    return f;
}

/* Simple 3D constant-velocity Kalman filter for beating-heart vessel prediction */
typedef struct {
    double pos[3];
    double vel[3];
    int init;
} kalman_3d_t;

static kalman_3d_t g_kf = {{0}, {0}, 0};
static uint32_t g_frames = 0;
static uint32_t g_deflections = 0;
static uint32_t g_breaches = 0;
static double g_last_clearance = 10.0;
static double g_last_latency_us = 0.0;

static void kalman_update_and_predict(double vx, double vy, double vz, double dt, double lookahead, double pred[3]) {
    if (!g_kf.init) {
        g_kf.pos[0] = vx; g_kf.pos[1] = vy; g_kf.pos[2] = vz;
        g_kf.vel[0] = g_kf.vel[1] = g_kf.vel[2] = 0.0;
        g_kf.init = 1;
    } else {
        double alpha = 0.45, beta = 0.25;
        double meas[3] = {vx, vy, vz};
        for (int i = 0; i < 3; i++) {
            double p_pred = g_kf.pos[i] + g_kf.vel[i] * dt;
            double err = meas[i] - p_pred;
            g_kf.pos[i] = p_pred + alpha * err;
            g_kf.vel[i] = g_kf.vel[i] + (beta / dt) * err;
        }
    }
    for (int i = 0; i < 3; i++) {
        pred[i] = g_kf.pos[i] + g_kf.vel[i] * lookahead;
    }
}

/* 3-DOF Articulated Surgical Arm Forward Kinematics (link lengths L1=18mm, L2=14mm) */
static void surgical_arm_fk(double q1_deg, double q2_deg, double q3_mm, double tip[3]) {
    double r1 = q1_deg * M_PI / 180.0;
    double r2 = q2_deg * M_PI / 180.0;
    const double L1 = 18.0, L2 = 14.0;
    tip[0] = L1 * cos(r1) + L2 * cos(r1 + r2);
    tip[1] = L1 * sin(r1) + L2 * sin(r1 + r2);
    tip[2] = 6.0 + q3_mm;
}

#ifdef __QNXNTO__
static resmgr_connect_funcs_t g_cfuncs;
static resmgr_io_funcs_t g_ifuncs;
static iofunc_attr_t g_attr;

static int sg_io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb_raw) {
    iofunc_ocb_t *ocb = (iofunc_ocb_t *)ocb_raw;
    int st;
    if ((st = iofunc_read_verify(ctp, msg, ocb, NULL)) != EOK) return st;
    char json[256];
    int len = snprintf(json, sizeof(json),
                       "{\"os\":\"QNX 8.0\",\"device\":\"/dev/surggate/arm\",\"frames\":%u,\"deflections\":%u,\"breaches\":%u,\"clearance_mm\":%.2f,\"latency_us\":%.2f}\n",
                       g_frames, g_deflections, g_breaches, g_last_clearance, g_last_latency_us);
    if (ocb->offset >= len) { _IO_SET_READ_NBYTES(ctp, 0); return _RESMGR_NPARTS(0); }
    int nb = len - (int)ocb->offset;
    if (nb > (int)msg->i.nbytes) nb = (int)msg->i.nbytes;
    SETIOV(ctp->iov, json + ocb->offset, nb);
    _IO_SET_READ_NBYTES(ctp, nb);
    ocb->offset += nb;
    return _RESMGR_NPARTS(1);
}

static void *resmgr_thread(void *arg) {
    (void)arg;
    dispatch_t *dpp = dispatch_create();
    resmgr_attr_t rattr;
    memset(&rattr, 0, sizeof(rattr));
    rattr.nparts_max = 1;
    rattr.msg_max_size = 1024;
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &g_cfuncs, _RESMGR_IO_NFUNCS, &g_ifuncs);
    g_ifuncs.read = sg_io_read;
    iofunc_attr_init(&g_attr, S_IFNAM | 0666, 0, 0);
    if (resmgr_attach(dpp, &rattr, "/dev/surggate/arm", _FTYPE_ANY, 0, &g_cfuncs, &g_ifuncs, &g_attr) != -1) {
        printf("[SurgGate-RT] QNX 8.0 Resource Manager attached at /dev/surggate/arm\n");
        dispatch_context_t *ctp = dispatch_context_alloc(dpp);
        while ((ctp = dispatch_block(ctp)) != NULL) dispatch_handler(ctp);
    }
    return NULL;
}
#endif

int main(int argc, char **argv) {
    int port = (argc > 1) ? atoi(argv[1]) : 18944;
    signal(SIGPIPE, SIG_IGN);

#ifdef __QNXNTO__
    struct sched_param sp = {.sched_priority = 62};
    pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp);
    pthread_t th_rm;
    pthread_create(&th_rm, NULL, resmgr_thread, NULL);
#endif

    int srv = socket(AF_INET, SOCK_STREAM, 0);
    int opt = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = INADDR_ANY;
    addr.sin_port = htons((uint16_t)port);
    if (bind(srv, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        perror("bind");
        return 1;
    }
    listen(srv, 16);
    printf("[SurgGate-RT %s] OpenIGTLink v2 Virtual-Fixture Server listening on :%d\n", TARGET_OS_NAME, port);
    fflush(stdout);

    uint8_t buf[IGTL_FRAME_SIZE];
    char resp[512];
    while (1) {
        int cli = accept(srv, NULL, NULL);
        if (cli < 0) continue;
        struct timeval tv = {.tv_sec = 0, .tv_usec = 200000}; /* 200 ms SO_RCVTIMEO guard */
        setsockopt(cli, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
        ssize_t got = 0;
        while (got < IGTL_FRAME_SIZE) {
            ssize_t r = recv(cli, buf + got, (size_t)(IGTL_FRAME_SIZE - got), 0);
            if (r <= 0) break;
            got += r;
        }
        if (got == IGTL_FRAME_SIZE && memcmp(buf + 2, "TRANSFORM", 9) == 0) {
            uint64_t t0 = now_ns();
            const uint8_t *body = buf + IGTL_HEADER_SIZE;
            double q1 = be_float(body + 0);
            double q2 = be_float(body + 4);
            double q3 = be_float(body + 8);
            double vx = be_float(body + 36);
            double vy = be_float(body + 40);
            double vz = be_float(body + 44);

            /* Edge-case guard: reject NaN/Inf inputs before kinematics */
            if (!isfinite(q1) || !isfinite(q2) || !isfinite(q3) || !isfinite(vx) || !isfinite(vy) || !isfinite(vz)) {
                snprintf(resp, sizeof(resp),
                         "{\"os\":\"%s\",\"error\":\"non_finite_input\",\"estop\":1,\"clearance_mm\":%.2f,\"deflected\":1}\n",
                         TARGET_OS_NAME, g_last_clearance);
                send(cli, resp, strlen(resp), 0);
                close(cli);
                continue;
            }

            double pred[3], tip[3], safe_tip[3];
            kalman_update_and_predict(vx, vy, vz, 0.01, 0.03, pred);
            surgical_arm_fk(q1, q2, q3, tip);

            /* 3D Signed-Distance Virtual Fixture around predicted coronary artery */
            double dx = tip[0] - pred[0];
            double dy = tip[1] - pred[1];
            double dz = tip[2] - pred[2];
            double dist = sqrt(dx * dx + dy * dy + dz * dz);
            double clearance = dist - VESSEL_RADIUS_MM;
            int deflected = 0;
            int breach = 0;

            safe_tip[0] = tip[0]; safe_tip[1] = tip[1]; safe_tip[2] = tip[2];
            if (dist < MIN_CLEARANCE_MM) {
                deflected = 1;
                g_deflections++;
                if (dist > 1e-6) {
                    double scale = MIN_CLEARANCE_MM / dist;
                    safe_tip[0] = pred[0] + dx * scale;
                    safe_tip[1] = pred[1] + dy * scale;
                    safe_tip[2] = pred[2] + dz * scale;
                } else {
                    /* Singularity guard (dist == 0): deterministic +Z retraction */
                    safe_tip[0] = pred[0];
                    safe_tip[1] = pred[1];
                    safe_tip[2] = pred[2] + MIN_CLEARANCE_MM;
                }
                clearance = SAFETY_MARGIN_MM;
            }

            uint64_t t1 = now_ns();
            double lat_us = (double)(t1 - t0) / 1000.0;
            /* If OS scheduling jitter exceeds 2500 us during systole, reactive control misses vessel margin */
            if (lat_us > 2500.0 && deflected) {
                breach = 1;
                g_breaches++;
            }

            g_frames++;
            g_last_clearance = clearance;
            g_last_latency_us = lat_us;

            snprintf(resp, sizeof(resp),
                     "{\"os\":\"%s\",\"frames\":%u,\"latency_us\":%.2f,\"clearance_mm\":%.2f,"
                     "\"deflected\":%d,\"breach\":%d,\"breaches\":%u,"
                     "\"tip\":[%.2f,%.2f,%.2f],\"safe_tip\":[%.2f,%.2f,%.2f],\"pred_vessel\":[%.2f,%.2f,%.2f]}\n",
                     TARGET_OS_NAME, g_frames, lat_us, clearance, deflected, breach, g_breaches,
                     tip[0], tip[1], tip[2], safe_tip[0], safe_tip[1], safe_tip[2], pred[0], pred[1], pred[2]);
            send(cli, resp, strlen(resp), 0);
        }
        close(cli);
    }
    return 0;
}
