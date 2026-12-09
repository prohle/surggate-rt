/*
 * SurgGate-RT — Virtual-Fixture Controller (QNX Neutrino 8.0 and Linux from the same C source)
 *
 * Input : OpenIGTLink v2 TRANSFORM frames (106 bytes). Application-specific packing (disclosed):
 *           body floats 0..2  = arm joint commands q1[deg], q2[deg], q3[mm]
 *           body floats 9..11 = MEASURED coronary-vessel position [mm] (3x4 matrix translation column)
 *           header timestamp  = acquisition time of the measurement (seconds)
 *         The rotation block therefore does NOT hold a valid rotation; this is a documented
 *         packing choice, not a standards-conformant pose.
 * Model : constant-gain alpha-beta tracker (NOT a covariance-tracking Kalman filter) with variable dt.
 * Fixture: the commanded tooltip must stay >= MIN_CLEARANCE_MM from BOTH the measured vessel centre
 *         and the predicted (30 ms ahead) vessel centre. The correction is the projection of the
 *         commanded tip out of the union of both exclusion spheres.
 * Timing: lat_us spans frame-decoded -> correction-computed only. It excludes the network, the host
 *         bridge and any actuator, and under QEMU it is emulated time. It is not a WCET bound.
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
#include <sys/time.h>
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
#define PRED_LOOKAHEAD_S    0.030
#define AB_ALPHA            0.45
#define AB_BETA             0.25
#define DT_MIN_S            0.001
#define DT_STALE_S          0.500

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

static uint32_t be_u32(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

/* ---- alpha-beta tracker -------------------------------------------------------------------- */
typedef struct {
    double pos[3], vel[3];
    double last_t;
    int init;
} ab_t;

static ab_t g_ab = {{0}, {0}, 0.0, 0};
static uint32_t g_frames = 0, g_deflections = 0, g_breaches = 0, g_stale_resets = 0;
static double g_last_clearance = 10.0, g_last_latency_us = 0.0;
static double g_err_sq_sum = 0.0;
static uint32_t g_err_n = 0;

static double norm3(const double v[3]) { return sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]); }

/* Returns dt used (0 when re-initialised). Accumulates one-step-ahead prediction error vs the new measurement. */
static double ab_update(const double meas[3], double t, int predict_on, double pred[3]) {
    double dt = t - g_ab.last_t;
    if (g_ab.init && dt == 0.0) {
        /* Same acquisition time as the previous frame (e.g. fixture on/off comparison of one input):
           reuse the tracker state, do not re-update or count prediction error twice. */
        for (int i = 0; i < 3; i++) pred[i] = predict_on ? g_ab.pos[i] + g_ab.vel[i] * PRED_LOOKAHEAD_S : meas[i];
        return 0.0;
    }
    if (!g_ab.init || dt < 0.0 || dt > DT_STALE_S) {
        if (g_ab.init) g_stale_resets++;
        for (int i = 0; i < 3; i++) { g_ab.pos[i] = meas[i]; g_ab.vel[i] = 0.0; }
        g_ab.init = 1;
        g_ab.last_t = t;
        for (int i = 0; i < 3; i++) pred[i] = meas[i];
        return 0.0;
    }
    if (dt < DT_MIN_S) dt = DT_MIN_S;
    double e2 = 0.0;
    for (int i = 0; i < 3; i++) {
        double p_pred = g_ab.pos[i] + g_ab.vel[i] * dt;
        double err = meas[i] - p_pred;
        e2 += err * err;
        g_ab.pos[i] = p_pred + AB_ALPHA * err;
        g_ab.vel[i] = g_ab.vel[i] + (AB_BETA / dt) * err;
    }
    g_err_sq_sum += e2;
    g_err_n++;
    g_ab.last_t = t;
    for (int i = 0; i < 3; i++) pred[i] = predict_on ? g_ab.pos[i] + g_ab.vel[i] * PRED_LOOKAHEAD_S : meas[i];
    return dt;
}

static double mono_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1e3 + (double)ts.tv_nsec / 1e6;
}

static void actuator_state(const char *s) {
    FILE *f = fopen("/tmp/actuator_state", "w");
    if (f) { fprintf(f, "%s\n", s); fclose(f); }
}

/* 3-DOF arm forward kinematics (planar 2-link + insertion): L1=18 mm, L2=14 mm */
static void surgical_arm_fk(double q1_deg, double q2_deg, double q3_mm, double tip[3]) {
    double r1 = q1_deg * M_PI / 180.0;
    double r2 = q2_deg * M_PI / 180.0;
    const double L1 = 18.0, L2 = 14.0;
    tip[0] = L1 * cos(r1) + L2 * cos(r1 + r2);
    tip[1] = L1 * sin(r1) + L2 * sin(r1 + r2);
    tip[2] = 6.0 + q3_mm;
}

static double dist3(const double a[3], const double b[3]) {
    double d[3] = {a[0] - b[0], a[1] - b[1], a[2] - b[2]};
    return norm3(d);
}

/* Push p out of the sphere (centre c, radius r). Singularity (p == c): deterministic +Z retraction. */
static int push_out(double p[3], const double c[3], double r) {
    double d[3] = {p[0] - c[0], p[1] - c[1], p[2] - c[2]};
    double n = norm3(d);
    if (n >= r) return 0;
    if (n > 1e-9) {
        double s = r / n;
        p[0] = c[0] + d[0] * s; p[1] = c[1] + d[1] * s; p[2] = c[2] + d[2] * s;
    } else {
        p[0] = c[0]; p[1] = c[1]; p[2] = c[2] + r;
    }
    return 1;
}

#ifdef __QNXNTO__
static resmgr_connect_funcs_t g_cfuncs;
static resmgr_io_funcs_t g_ifuncs;
static iofunc_attr_t g_attr;

static int sg_io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb_raw) {
    iofunc_ocb_t *ocb = (iofunc_ocb_t *)ocb_raw;
    int st;
    if ((st = iofunc_read_verify(ctp, msg, ocb, NULL)) != EOK) return st;
    char json[320];
    int len = snprintf(json, sizeof(json),
                       "{\"os\":\"QNX 8.0\",\"device\":\"/dev/surggate/arm\",\"frames\":%u,\"deflections\":%u,\"breaches\":%u,"
                       "\"clearance_mm\":%.2f,\"latency_us\":%.2f}\n",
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
    printf("EVT CONTROLLER_START mono_ms=%.3f\n", mono_ms());
    fflush(stdout);
    int first_valid_done = 0;

    uint8_t buf[IGTL_FRAME_SIZE];
    char resp[1280];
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
            double q1 = be_float(body + 0), q2 = be_float(body + 4), q3 = be_float(body + 8);
            double meas[3] = {be_float(body + 36), be_float(body + 40), be_float(body + 44)};
            /* Mode words (disclosed packing): float3 != 0 -> fixture OFF; float4 < 0.5 -> no prediction. */
            int fixture_off = (be_float(body + 12) != 0.0f);
            int predict_on = (be_float(body + 16) >= 0.5f);
            double t_meas = (double)be_u32(buf + 34) + (double)be_u32(buf + 38) / 4294967296.0;

            if (!isfinite(q1) || !isfinite(q2) || !isfinite(q3) || !isfinite(meas[0]) || !isfinite(meas[1]) ||
                !isfinite(meas[2])) {
                snprintf(resp, sizeof(resp),
                         "{\"os\":\"%s\",\"error\":\"non_finite_input\",\"estop\":1,\"clearance_mm\":%.2f,\"deflected\":1}\n",
                         TARGET_OS_NAME, g_last_clearance);
                send(cli, resp, strlen(resp), 0);
                close(cli);
                continue;
            }

            double pred[3], tip[3], safe[3];
            double dt = ab_update(meas, t_meas, predict_on, pred);
            surgical_arm_fk(q1, q2, q3, tip);

            /* Signed clearance of the COMMANDED tip to the vessel surface, against measured and predicted centres */
            double cm = dist3(tip, meas) - VESSEL_RADIUS_MM;
            double cp = dist3(tip, pred) - VESSEL_RADIUS_MM;
            double clr_cmd = cm < cp ? cm : cp;
            const char *binding = (cm <= cp) ? "measured" : "predicted";

            safe[0] = tip[0]; safe[1] = tip[1]; safe[2] = tip[2];
            int deflected = 0;
            for (int it = 0; it < 4 && !fixture_off; it++) {
                int a = push_out(safe, meas, MIN_CLEARANCE_MM);
                int b = push_out(safe, pred, MIN_CLEARANCE_MM);
                if (a || b) deflected = 1;
                if (!a && !b) break;
            }
            double fm = dist3(safe, meas) - VESSEL_RADIUS_MM;
            double fp = dist3(safe, pred) - VESSEL_RADIUS_MM;
            double clr_fix = fm < fp ? fm : fp;
            int breach = (clr_fix < 0.0) ? 1 : 0; /* tip inside the vessel after (optional) correction */
            if (deflected) g_deflections++;
            if (breach && !fixture_off) g_breaches++;
            double corr_mm = dist3(safe, tip);

            uint64_t t1 = now_ns();
            double lat_us = (double)(t1 - t0) / 1000.0;
            double rms = g_err_n ? sqrt(g_err_sq_sum / (double)g_err_n) : 0.0;

            g_frames++;
            g_last_clearance = clr_fix;
            g_last_latency_us = lat_us;
            if (!first_valid_done) {
                first_valid_done = 1;
                actuator_state("RUN");
                printf("EVT FIRST_VALID_FRAME mono_ms=%.3f\n", mono_ms());
                fflush(stdout);
#ifdef __QNXNTO__
                trace_logf(_NTO_TRACE_USERFIRST, "SURGGATE_RUN pid=%d prio=62f mono_ms=%.3f", (int)getpid(), mono_ms());
#endif
            }
#ifdef __QNXNTO__
            if (deflected && (g_deflections <= 5 || (g_deflections % 25) == 0)) {
                trace_logf(_NTO_TRACE_USERFIRST + 1, "SURGGATE_DEFLECT frame=%u cmd=%.2f fix=%.2f corr=%.2f lat_us=%.2f",
                           g_frames, clr_cmd, clr_fix, corr_mm, lat_us);
            }
#endif

            snprintf(resp, sizeof(resp),
                     "{\"os\":\"%s\",\"model\":\"alpha-beta\",\"fixture\":%d,\"predict\":%d,\"frames\":%u,\"latency_us\":%.2f,\"dt_ms\":%.2f,"
                     "\"clearance_cmd_mm\":%.2f,\"clearance_mm\":%.2f,\"deflected\":%d,\"binding\":\"%s\","
                     "\"corr_mm\":%.2f,\"breach\":%d,\"breaches\":%u,\"stale_resets\":%u,"
                     "\"pred_rms_mm\":%.3f,\"pred_n\":%u,"
                     "\"tip\":[%.2f,%.2f,%.2f],\"safe_tip\":[%.2f,%.2f,%.2f],"
                     "\"meas_vessel\":[%.2f,%.2f,%.2f],\"pred_vessel\":[%.2f,%.2f,%.2f]}\n",
                     TARGET_OS_NAME, !fixture_off, predict_on, g_frames, lat_us, dt * 1000.0, clr_cmd, clr_fix, deflected, binding, corr_mm,
                     breach, g_breaches, g_stale_resets, rms, g_err_n, tip[0], tip[1], tip[2], safe[0], safe[1],
                     safe[2], meas[0], meas[1], meas[2], pred[0], pred[1], pred[2]);
            send(cli, resp, strlen(resp), 0);
        }
        close(cli);
    }
    return 0;
}
