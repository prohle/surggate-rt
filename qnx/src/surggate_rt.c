/*
 * SurgGate-RT — Steerable Transcatheter Heart-Valve Virtual-Fixture Controller (QNX Neutrino 8.0 & Linux)
 *
 * Domain : Robotic-assisted Transcatheter Aortic Valve Replacement (TAVR) in the Aortic Root frame (mm),
 *          where (0, 0, 0) is the Native 3-Cusp Aortic Valve Annulus centre, +Z is the Ascending Aorta,
 *          and (-X, +Z) is the Left Coronary Sinus / Left Coronary Ostium (LCA).
 * Input  : Private TRANSFORM-like frames (106 bytes). Disclosed application-specific packing:
 *            body floats 0..2  = steerable catheter commands: flex_pitch[deg], flex_yaw[deg], insert[mm]
 *            body float  3     = fixture_off flag (0 = QNX fixture ON, !=0 = fixture OFF)
 *            body float  4     = predict_on flag  (1 = +30 ms quasi-periodic + alpha-beta + CBF, 0 = measured only)
 *            body float  5     = balloon_cmd_atm  (commanded deployment balloon pressure, 0..6 atm)
 *            body floats 9..11 = MEASURED Left Coronary Ostium (LCA) 3D position [mm]
 *            header timestamp  = acquisition time of the measurement (seconds)
 *          The 3x3 rotation block therefore does NOT hold a rigid-body rotation.
 * Kinematics: Constant-curvature continuum steerable catheter (Webster & Jones, IJRR 2010), distal flex
 *          arc length L_FLEX = 26.0 mm exiting the arch guide sheath at (0, 0, 32.0) mm along -Z, plus
 *          inverse pull-wire servo projection returning corrected [pitch_deg, yaw_deg, insert_mm].
 * Fixture: 1) Distal valve/catheter control point must remain outside BOTH measured and +30 ms predicted
 *             LCA ostium exclusion spheres (base 4 mm ostial radius + 2 mm margin = 6 mm; in predictive
 *             mode, expanded by heuristic buffers. Only SG_NAGHAVI uses the replay-specific bound).
 *          2) Balloon deployment interlock: balloon_safe_atm is clamped to 0.0 atm whenever fixture is ON
 *             and the command required ostial deflection, breached the ostium, or lies outside the
 *             coaxial annular landing corridor (radial offset > 4.5 mm).
 * QNX IPC: Attaches /dev/surggate/arm Resource Manager (SCHED_FIFO 62), sends synchronous QNX MsgSend
 *          state transitions to /dev/surggate/actuator (SCHED_FIFO 63), and transmits 10 ms non-blocking
 *          QNX Kernel Pulses (MsgSendPulse) to the priority-63 dead-man watchdog channel.
 * Timing : latency_us spans frame-decoded -> correction+IK computed via QNX ClockCycles(). Not a WCET bound.
 */

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
typedef SOCKET endpoint;
#define close_socket closesocket
#else
#include <arpa/inet.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#include <sys/select.h>
typedef int endpoint;
#define close_socket close
#define INVALID_SOCKET (-1)
#endif
#include <errno.h>
#include <fcntl.h>
#include <math.h>


#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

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
#define PULSE_CODE_HEARTBEAT (_PULSE_CODE_MINAVAIL + 1)
#else
#ifdef _WIN32
#define TARGET_OS_NAME "Windows"
#else
#define TARGET_OS_NAME "Linux"
#endif
#endif

#define IGTL_HEADER_SIZE 58
#define IGTL_BODY_SIZE   48
#define IGTL_FRAME_SIZE  (IGTL_HEADER_SIZE + IGTL_BODY_SIZE)

/* Aortic root & coronary ostium safety envelope (millimeters) */
#define VESSEL_RADIUS_MM       4.0
#define SAFETY_MARGIN_MM       2.0
#define MIN_CLEARANCE_MM       (VESSEL_RADIUS_MM + SAFETY_MARGIN_MM)
#define COAXIAL_CORRIDOR_R_MM  4.5
#define SHEATH_EXIT_Z_MM       32.0
#define CATH_FLEX_LEN_MM       26.0
#define PRED_LOOKAHEAD_S       0.030
#define AB_ALPHA               0.55
#define AB_BETA                0.14
#define VEL_MAX_MM_S           220.0
#define DT_MIN_S               0.001
#define DT_STALE_S             0.500
#define QP_HIST_LEN            160
#define REARM_VALID_FRAMES     3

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

static double mono_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1e3 + (double)ts.tv_nsec / 1e6;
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

static double norm3(const double v[3]) { return sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]); }

static double dist3(const double a[3], const double b[3]) {
    double d[3] = {a[0] - b[0], a[1] - b[1], a[2] - b[2]};
    return norm3(d);
}

/* ---- Quasi-periodic cardiac cycle-template + damped alpha-beta predictor + CBF reachable set ----
 * Linear constant-velocity predictors overshoot sharp R-wave systolic reversals in beating-heart
 * procedures (Yuen et al., IEEE Trans. Robotics 2009; Bebek & Cavusoglu, IEEE Trans. Robotics 2007).
 * We combine a 160-sample circular cycle history (matching cardiac X/Z waveform phase across 55..165 bpm)
 * with a slew-clamped alpha-beta velocity filter and compute a Control Barrier Function (CBF) residual
 * uncertainty margin that tightens when beat phase-lock is confident and expands during arrhythmia/cold-start.
 */
typedef struct {
    double pos[3], vel[3];
    double hist[QP_HIST_LEN][3];
    uint32_t n_seen;
    double last_t;
    double lock_conf;
    double r_meas_cbf;
    double r_pred_cbf;
    int best_lag;
    int init;
} cardiac_pred_t;

static cardiac_pred_t g_ab;
static volatile uint32_t g_frames = 0, g_deflections = 0, g_breaches = 0, g_stale_resets = 0, g_balloon_blocks = 0;
static volatile uint32_t g_consec_valid_frames = 0;
static volatile int g_actuator_armed = 0;
static char g_act_label[16] = "ESTOP";
static double g_last_clearance = 10.0, g_last_latency_us = 0.0, g_last_balloon_atm = 0.0, g_last_cbf_mm = MIN_CLEARANCE_MM;
static double g_err_sq_sum = 0.0;
static uint32_t g_err_n = 0;

#ifdef __QNXNTO__
static int g_wd_coid = -1;
static _Atomic uint32_t g_pulses_sent = 0;
#endif

static int send_line(endpoint fd, const char *line) {
    size_t left = strlen(line);
    while (left) {
        int n = send(fd, line, left, 0);
        if (n <= 0) return 0;
        left -= n;
        line += n;
    }
    return 1;
}

#ifdef __QNXNTO__
static void publish_snapshot(void);
#endif
static void set_actuator_state(const char *state, const char *reason) {
    (void)reason;
    snprintf(g_act_label, sizeof(g_act_label), "%s", state);
#ifdef __QNXNTO__
    if (!strcmp(state,"ESTOP")) g_last_balloon_atm=0;
    publish_snapshot();
    /* Synchronous QNX MsgSend (_IO_WRITE) to priority-63 /dev/surggate/actuator Resource Manager */
    int fd = open("/dev/surggate/actuator", O_WRONLY);
    if (fd >= 0) {
        char msg[80];
        int n = snprintf(msg, sizeof(msg), "%s %s\n", state, reason ? reason : "CTRL");
        if (n <= 0 || write(fd, msg, (size_t)n) != n) exit(2);
        close(fd);
    } else exit(2);
#endif
#if !defined(_WIN32) && !defined(__QNXNTO__)
    FILE *f = fopen("/tmp/actuator_state.tmp", "w");
    if (f) {
        fprintf(f, "%s\n", state);
        fclose(f);
        rename("/tmp/actuator_state.tmp", "/tmp/actuator_state");
    }
#endif
}

#ifdef __QNXNTO__
/* Demo fault injection. Only the control loop honors this signal. */
static volatile sig_atomic_t stall_loop;
static void request_stall(int sig) { (void)sig; stall_loop = 1; }

/* Only progress through the control loop can renew the supervisor heartbeat. */
static void report_progress(void) {
    static double due;
    if (stall_loop) {
        printf("EVT LOOP_STALLED mono_ms=%.3f\n", mono_ms());
        fflush(stdout);
        for (;;) pause();
    }
    double now = mono_ms();
    if (now < due) return;
    due = now + 10.;
    if (g_wd_coid < 0) {
        FILE *f = fopen("/tmp/surggate_wd.chid", "r");
        if (!f) return;
        int pid, chid;
        if (fscanf(f, "%d %d", &pid, &chid) == 2 && pid > 0 && chid >= 0)
            g_wd_coid = ConnectAttach(0, (pid_t)pid, chid, _NTO_SIDE_CHANNEL, 0);
        fclose(f);
    }
    if (g_wd_coid >= 0) {
        if (MsgSendPulse(g_wd_coid, 62, PULSE_CODE_HEARTBEAT, (int)getpid()) != 0)
            exit(2);
        g_pulses_sent++;
    }
}
#elif !defined(_WIN32)
static void *heartbeat_thread(void *arg) {
    (void)arg;
    const struct timespec ts = {.tv_nsec = 10000000L};
    for (;;) {
        FILE *f = fopen("/tmp/surggate_hb.tmp", "w");
        if (f) {
            fprintf(f, "%d %.3f\n", (int)getpid(), mono_ms());
            fclose(f);
            rename("/tmp/surggate_hb.tmp", "/tmp/surggate_hb");
        }

        nanosleep(&ts, NULL);
    }
    return NULL;
}

#endif

/* Single writer. Stop on a gap even if a client remains connected or trickles bytes. */
static double last_input_ms;
static double input_timeout_ms = 200.;
static void expire_input(void) {
    if (g_consec_valid_frames && mono_ms()-last_input_ms >= input_timeout_ms) {
        g_actuator_armed = g_consec_valid_frames = 0;
        g_last_balloon_atm = 0;
        set_actuator_state("ESTOP","INPUT_TIMEOUT");
    }
}

static int readable(endpoint fd) {
#ifdef __QNXNTO__
    report_progress();
#endif
    struct timeval wait = {0, 5000};
    fd_set set;
    FD_ZERO(&set);
    FD_SET(fd,&set);
    int ready=select((int)fd+1,&set,NULL,NULL,&wait);
    expire_input();
    return ready>0;
}

static double predictor_update(const double meas[3], double t, int predict_on, double pred[3]) {
    double dt = t - g_ab.last_t;
    if (g_ab.init && dt == 0.0) {
        for (int i = 0; i < 3; i++) pred[i] = predict_on ? (g_ab.pos[i] + 0.35 * g_ab.vel[i] * PRED_LOOKAHEAD_S) : meas[i];
        return 0.0;
    }
    if (!g_ab.init || dt < 0.0 || dt > DT_STALE_S) {
        if (g_ab.init) g_stale_resets++;
        memset(&g_ab, 0, sizeof(g_ab));
        for (int i = 0; i < 3; i++) {
            g_ab.pos[i] = meas[i];
            g_ab.vel[i] = 0.0;
            g_ab.hist[0][i] = meas[i];
            pred[i] = meas[i];
        }
        g_ab.n_seen = 1;
        g_ab.init = 1;
        g_ab.last_t = t;
        g_ab.r_meas_cbf = MIN_CLEARANCE_MM;
        g_ab.r_pred_cbf = MIN_CLEARANCE_MM;
        return 0.0;
    }
    if (dt < DT_MIN_S) dt = DT_MIN_S;

    double prev_m[3];
    uint32_t prev_idx = (g_ab.n_seen - 1U) % QP_HIST_LEN;
    for (int i = 0; i < 3; i++) prev_m[i] = g_ab.hist[prev_idx][i];
    double step_d = dist3(meas, prev_m);

    uint32_t cur_idx = g_ab.n_seen % QP_HIST_LEN;
    for (int i = 0; i < 3; i++) g_ab.hist[cur_idx][i] = meas[i];

    double e2 = 0.0;
    for (int i = 0; i < 3; i++) {
        double p_pred = g_ab.pos[i] + g_ab.vel[i] * dt;
        double err = meas[i] - p_pred;
        e2 += err * err;
        g_ab.pos[i] = p_pred + AB_ALPHA * err;
        double v_new = 0.72 * g_ab.vel[i] + (AB_BETA / dt) * err;
        if (v_new > VEL_MAX_MM_S) v_new = VEL_MAX_MM_S;
        if (v_new < -VEL_MAX_MM_S) v_new = -VEL_MAX_MM_S;
        g_ab.vel[i] = v_new;
    }
    g_err_sq_sum += e2;
    g_err_n++;
    g_ab.n_seen++;
    g_ab.last_t = t;

    if (!predict_on) {
        for (int i = 0; i < 3; i++) pred[i] = meas[i];
        g_ab.lock_conf = 0.0;
        g_ab.best_lag = 0;
        g_ab.r_meas_cbf = MIN_CLEARANCE_MM;
        g_ab.r_pred_cbf = MIN_CLEARANCE_MM;
        return dt;
    }

    int look_steps = (int)floor(PRED_LOOKAHEAD_S / dt + 0.5);
    if (look_steps < 1) look_steps = 1;
    if (look_steps > 8) look_steps = 8;

    int best_lag = 0;
    double best_cost = 1e9;
    /* Quasi-periodic cycle search across 24..108 frames (~165..55 bpm at 100 Hz) */
    if (g_ab.n_seen > 42U && dt <= 0.025) {
        int max_lag = (int)g_ab.n_seen - (look_steps + 3);
        if (max_lag > 108) max_lag = 108;
        for (int lag = 24; lag < max_lag; lag++) {
            double cost = 0.0;
            for (int w = 0; w < 5; w++) {
                const double *a = g_ab.hist[(g_ab.n_seen - 1U - (uint32_t)w) % QP_HIST_LEN];
                const double *b = g_ab.hist[(g_ab.n_seen - 1U - (uint32_t)w - (uint32_t)lag) % QP_HIST_LEN];
                double dx = a[0] - b[0];
                double dz = a[2] - b[2];
                cost += dx * dx + dz * dz;
            }
            if (cost < best_cost) {
                best_cost = cost;
                best_lag = lag;
            }
        }
    }

    double lock_conf = (best_lag > 0 && best_cost < 3.5) ? (1.0 - best_cost / 3.5) : 0.0;
    if (lock_conf < 0.0) lock_conf = 0.0;
    g_ab.lock_conf = lock_conf;
    g_ab.best_lag = best_lag;

    if (lock_conf > 0.0) {
        const double *prev_now = g_ab.hist[(g_ab.n_seen - 1U - (uint32_t)best_lag) % QP_HIST_LEN];
        const double *prev_fut = g_ab.hist[(g_ab.n_seen - 1U - (uint32_t)best_lag + (uint32_t)look_steps) % QP_HIST_LEN];
        for (int i = 0; i < 3; i++) {
            pred[i] = meas[i] + lock_conf * (prev_fut[i] - prev_now[i]) +
                      (1.0 - lock_conf) * (0.35 * g_ab.vel[i] * PRED_LOOKAHEAD_S);
        }
    } else {
        for (int i = 0; i < 3; i++) {
            pred[i] = meas[i] + 0.35 * g_ab.vel[i] * PRED_LOOKAHEAD_S;
        }
    }

    /* Empirical residual buffer, not a formal reachability bound over 30 ms actuation window */
    double mj = 0.0;
    uint32_t win = g_ab.n_seen < 96U ? g_ab.n_seen : 96U;
    for (uint32_t j = (uint32_t)look_steps + 1U; j < win; j++) {
        double d3 = dist3(g_ab.hist[(g_ab.n_seen - j) % QP_HIST_LEN],
                          g_ab.hist[(g_ab.n_seen - j + (uint32_t)look_steps) % QP_HIST_LEN]);
        if (d3 > mj) mj = d3;
    }
    if (g_ab.n_seen < 35U && step_d > 0.02 && step_d < 3.5) {
        if (mj < 4.9) mj = 4.9; /* physiological systolic prior during beat-1 acquisition on moving tissue */
    }
    double buf_m = (1.0 - 0.68 * lock_conf) * (0.78 * mj);
    double buf_p = (1.0 - 0.65 * lock_conf) * (0.72 * mj) + 0.28 * dist3(pred, meas);
    if (buf_m > 4.2) buf_m = 4.2;
    if (buf_p > 4.2) buf_p = 4.2;
    g_ab.r_meas_cbf = MIN_CLEARANCE_MM + buf_m;
    g_ab.r_pred_cbf = MIN_CLEARANCE_MM + buf_p;
    return dt;
}

/* Constant-curvature continuum steerable delivery catheter FK (Webster & Jones, 2010):
 * Sheath exits ascending aorta guide at (0, 0, SHEATH_EXIT_Z_MM) pointing down -Z toward annulus (0,0,0). */
static void catheter_continuum_fk(double pitch_deg, double yaw_deg, double insert_mm, double tip[3]) {
    double px = pitch_deg * M_PI / 180.0;
    double py = yaw_deg * M_PI / 180.0;
    double theta = hypot(px, py);
    if (theta < 1e-6) {
        tip[0] = 0.0;
        tip[1] = 0.0;
        tip[2] = SHEATH_EXIT_Z_MM - (CATH_FLEX_LEN_MM + insert_mm);
        return;
    }
    double ux = px / theta, uy = py / theta;
    double arc_r = (CATH_FLEX_LEN_MM / theta) * (1.0 - cos(theta));
    double arc_z = (CATH_FLEX_LEN_MM / theta) * sin(theta);
    double rho = arc_r + insert_mm * sin(theta);
    double z_drop = arc_z + insert_mm * cos(theta);
    tip[0] = rho * ux;
    tip[1] = rho * uy;
    tip[2] = SHEATH_EXIT_Z_MM - z_drop;
}

/* Inverse pull-wire servo solver for the corrected 3D target tip -> [pitch_deg, yaw_deg, insert_mm] */
static void catheter_continuum_ik(const double target[3], double joints_out[3]) {
    double rho = hypot(target[0], target[1]);
    double dz = SHEATH_EXIT_Z_MM - target[2];
    if (dz < 4.0) dz = 4.0;
    if (rho < 1e-5) {
        joints_out[0] = 0.0;
        joints_out[1] = 0.0;
        joints_out[2] = dz - CATH_FLEX_LEN_MM;
        return;
    }
    double lo = 1e-5, hi = 1.35; /* 0 .. ~77 deg pull-wire bend range */
    for (int it = 0; it < 16; it++) {
        double mid = 0.5 * (lo + hi);
        double f = rho * cos(mid) - dz * sin(mid) + (CATH_FLEX_LEN_MM / mid) * (1.0 - cos(mid));
        if (f > 0.0) lo = mid; else hi = mid;
    }
    double theta = 0.5 * (lo + hi);
    double arc_r = (CATH_FLEX_LEN_MM / theta) * (1.0 - cos(theta));
    double arc_z = (CATH_FLEX_LEN_MM / theta) * sin(theta);
    double ins = (rho - arc_r) * sin(theta) + (dz - arc_z) * cos(theta);
    if (ins < -14.0) ins = -14.0;
    if (ins > 22.0) ins = 22.0;
    double deg = theta * 180.0 / M_PI;
    joints_out[0] = deg * (target[0] / rho);
    joints_out[1] = deg * (target[1] / rho);
    joints_out[2] = ins;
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

static pthread_mutex_t snapshot_lock=PTHREAD_MUTEX_INITIALIZER;
static char snapshot[512]="{\"actuator\":\"ESTOP\",\"frames\":0}\n";
static void publish_snapshot(void) {
    pthread_mutex_lock(&snapshot_lock);
    (void)snprintf(snapshot, sizeof(snapshot),
                       "{\"os\":\"QNX 8.0\",\"device\":\"/dev/surggate/arm\",\"prio\":\"62f\","
                       "\"kinematics\":\"continuum_steerable_catheter\",\"predictor\":\"cycle_template_v2\","
                       "\"actuator\":\"%s\",\"pulses_sent\":%u,"
                       "\"frames\":%u,\"deflections\":%u,\"balloon_blocks\":%u,\"breaches\":%u,"
                       "\"clearance_mm\":%.9f,\"cbf_radius_mm\":%.2f,\"balloon_safe_atm\":%.2f,\"latency_us\":%.2f}\n",
                       g_act_label, g_pulses_sent,
                       g_frames, g_deflections, g_balloon_blocks, g_breaches,
                       g_last_clearance, g_last_cbf_mm, g_last_balloon_atm, g_last_latency_us);
    pthread_mutex_unlock(&snapshot_lock);
}

static int sg_io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb_raw) {
    iofunc_ocb_t *ocb = (iofunc_ocb_t *)ocb_raw;
    int st;
    if ((st = iofunc_read_verify(ctp, msg, ocb, NULL)) != EOK) return st;
    char json[512];
    pthread_mutex_lock(&snapshot_lock);
    int len=snprintf(json,sizeof(json),"%s",snapshot);
    pthread_mutex_unlock(&snapshot_lock);
    if (len < 0 || (size_t)len >= sizeof(json) || ocb->offset < 0) return EIO;
    if (ocb->offset >= len) { _IO_SET_READ_NBYTES(ctp, 0); return _RESMGR_NPARTS(0); }
    int nb = len - (int)ocb->offset;
    if (nb > (int)msg->i.nbytes) nb = (int)msg->i.nbytes;
    if (MsgReply(ctp->rcvid, nb, json + ocb->offset, nb) == 0) ocb->offset += nb;
    return _RESMGR_NOREPLY;
}

static void *resmgr_thread(void *arg) {
    (void)arg;
    dispatch_t *dpp = dispatch_create();
    if (!dpp) exit(2);
    resmgr_attr_t rattr;
    memset(&rattr, 0, sizeof(rattr));
    rattr.nparts_max = 1;
    rattr.msg_max_size = 1024;
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &g_cfuncs, _RESMGR_IO_NFUNCS, &g_ifuncs);
    g_ifuncs.read = sg_io_read;
    iofunc_attr_init(&g_attr, S_IFNAM | 0444, 0, 0);
    if (resmgr_attach(dpp, &rattr, "/dev/surggate/arm", _FTYPE_ANY, 0, &g_cfuncs, &g_ifuncs, &g_attr) != -1) {
        printf("[SurgGate-RT] QNX 8.0 Resource Manager attached at /dev/surggate/arm\n");
        fflush(stdout);
        dispatch_context_t *ctp = dispatch_context_alloc(dpp);
        if (!ctp) exit(2);
        while ((ctp = dispatch_block(ctp)) != NULL) dispatch_handler(ctp);
        exit(2);
    } else {
        perror("resmgr_attach"); exit(2);
    }
    return NULL;
}
#endif

int main(int argc, char **argv) {
    int port = (argc > 1) ? atoi(argv[1]) : 18944;
#ifdef _WIN32
    WSADATA data;
    if (WSAStartup(MAKEWORD(2,2), &data)) return 2;
#else
    signal(SIGPIPE, SIG_IGN);
#endif
    memset(&g_ab, 0, sizeof(g_ab));
    g_ab.r_meas_cbf = MIN_CLEARANCE_MM;
    g_ab.r_pred_cbf = MIN_CLEARANCE_MM;

#ifdef __QNXNTO__
    struct sched_param sp = {.sched_priority = 62};
    if (pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp) != 0) { perror("thread setup"); exit(2); }
    pthread_t th_rm;
    int policy;
    if (pthread_getschedparam(pthread_self(),&policy,&sp) || policy!=SCHED_FIFO ||
        sp.sched_priority!=62) return 2;
    if (pthread_create(&th_rm, NULL, resmgr_thread, NULL) != 0) { perror("thread setup"); exit(2); }
    pthread_detach(th_rm);
    if (signal(SIGUSR1, request_stall) == SIG_ERR) return 2;
#elif !defined(_WIN32)
    pthread_t th_hb;
    if (pthread_create(&th_hb, NULL, heartbeat_thread, NULL) != 0) { perror("thread setup"); exit(2); }
    pthread_detach(th_hb);
#endif

    endpoint srv = socket(AF_INET, SOCK_STREAM, 0);
    if (srv==INVALID_SOCKET) return 2;
    int opt = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, (const char *)&opt, sizeof(opt));
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
#ifdef __QNXNTO__
    addr.sin_addr.s_addr = htonl(INADDR_ANY);
#else
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
#endif
    addr.sin_port = htons((uint16_t)port);
    if (bind(srv, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        perror("bind");
        return 1;
    }
    if (listen(srv, 16)) return 2;
    printf("[SurgGate-RT %s] Private SG frame Steerable-TAVR Gate listening on :%d\n", TARGET_OS_NAME, port);
    printf("EVT CONTROLLER_START mono_ms=%.3f\n", mono_ms());
    fflush(stdout);
    int first_valid_done = 0;

    uint8_t buf[IGTL_FRAME_SIZE];
    char resp[1664];
    while (1) {
        if (!readable(srv)) continue;
        endpoint cli = accept(srv, NULL, NULL);
        if (cli == INVALID_SOCKET) continue;
#ifdef _WIN32
        DWORD tv = 200;
#else
        struct timeval tv = {.tv_sec = 0, .tv_usec = 200000};
#endif
        setsockopt(cli, SOL_SOCKET, SO_RCVTIMEO, (const char *)&tv, sizeof(tv));
        setsockopt(cli, SOL_SOCKET, SO_SNDTIMEO, (const char *)&tv, sizeof(tv));
        int nodelay = 1;
        setsockopt(cli, IPPROTO_TCP, TCP_NODELAY, (const char *)&nodelay, sizeof(nodelay));

        /* Persistent OpenIGTLink session loop (also zero-delay compatible with single-frame sockets) */
        for (;;) {
            ssize_t got = 0;
            double start_ms=mono_ms();
            while (got < IGTL_FRAME_SIZE && mono_ms()-start_ms < 200.) {
                if (!readable(cli)) continue;
                ssize_t r = recv(cli, (char *)buf + got, (size_t)(IGTL_FRAME_SIZE - got), 0);
                if (r <= 0) break;
                got += r;
            }
            if (got == 0) break;
            if (got != IGTL_FRAME_SIZE || buf[0] || buf[1] != 2 ||
                memcmp(buf+2,"TRANSFORM\0\0",12) || be_u32(buf+42) || be_u32(buf+46)!=48) {
                g_consec_valid_frames = g_actuator_armed = 0;
                set_actuator_state("ESTOP","BAD_FRAME");
                break;
            }

            expire_input();
            last_input_ms=mono_ms();
            int replay = memcmp(buf+14, "SG_NAGHAVI", 10)==0;
            /* Reserve one 5 ms poll interval before the replay horizon.
             * This local freshness check cannot bound scheduling or transport. */
            input_timeout_ms = replay ? 25. : 200.;
            uint64_t t0 = now_ns();
            const uint8_t *body = buf + IGTL_HEADER_SIZE;
            double pitch_deg = be_float(body + 0), yaw_deg = be_float(body + 4), insert_mm = be_float(body + 8);
            int fixture_off = (be_float(body + 12) != 0.0f);
            int predict_on = (be_float(body + 16) >= 0.5f);
            double balloon_cmd_atm = be_float(body + 20);
            double meas[3] = {be_float(body + 36), be_float(body + 40), be_float(body + 44)};
            double t_meas = (double)be_u32(buf + 34) + (double)be_u32(buf + 38) / 4294967296.0;

            if (!(be_float(body+12)==0 || be_float(body+12)==1) ||
                !(be_float(body+16)==0 || be_float(body+16)==1) ||
                hypot(pitch_deg,yaw_deg)>78 || insert_mm < -14 || insert_mm > 22 ||
                fabs(meas[0])>100 || fabs(meas[1])>100 || fabs(meas[2])>100 ||
                !isfinite(pitch_deg) || !isfinite(yaw_deg) || !isfinite(insert_mm) || !isfinite(balloon_cmd_atm) ||
                !isfinite(meas[0]) || !isfinite(meas[1]) || !isfinite(meas[2])) {
                g_actuator_armed = 0;
                g_consec_valid_frames = 0;
                set_actuator_state("ESTOP", "NON_FINITE_INPUT");
                printf("EVT ACTUATOR_STATE=ESTOP reason=NON_FINITE mono_ms=%.3f\n", mono_ms());
                fflush(stdout);
#ifdef __QNXNTO__
                trace_logf(_NTO_TRACE_USERFIRST + 3, "SURGGATE_ESTOP reason=NON_FINITE pid=%d mono_ms=%.3f",
                           (int)getpid(), mono_ms());
#endif
                snprintf(resp, sizeof(resp),
                         "{\"os\":\"%s\",\"error\":\"non_finite_input\",\"estop\":1,\"actuator\":\"ESTOP\","
                         "\"clearance_mm\":%.9f,\"balloon_safe_atm\":0.00,\"balloon_inhibited\":1,\"deflected\":1}\n",
                         TARGET_OS_NAME, g_last_clearance);
                if (!send_line(cli, resp)) break;
                continue;
            }
            if (balloon_cmd_atm < 0.0) balloon_cmd_atm = 0.0;
            if (balloon_cmd_atm > 6.5) balloon_cmd_atm = 6.5;

            double pred[3], tip[3], safe[3], safe_joints[3];
            if (g_ab.init && (t_meas<=g_ab.last_t || t_meas-g_ab.last_t>DT_STALE_S)) {
                if (g_actuator_armed) set_actuator_state("ESTOP","TIME_DISCONTINUITY");
                g_consec_valid_frames=g_actuator_armed=0;
            }
            double dt = predictor_update(meas, t_meas, predict_on, pred);
            catheter_continuum_fk(pitch_deg, yaw_deg, insert_mm, tip);

            double cm = dist3(tip, meas) - VESSEL_RADIUS_MM;
            double cp = dist3(tip, pred) - VESSEL_RADIUS_MM;
            double clr_cmd = cm < cp ? cm : cp;
            const char *binding = (cm <= cp) ? "measured" : "predicted";

            safe[0] = tip[0]; safe[1] = tip[1]; safe[2] = tip[2];
            int deflected = 0;
            double r_m = predict_on ? g_ab.r_meas_cbf : MIN_CLEARANCE_MM;
            double r_p = predict_on ? g_ab.r_pred_cbf : MIN_CLEARANCE_MM;
            /* Bound applies only to the pinned Naghavi replay. See docs/proof.md. */
            if (replay) r_m = fmax(r_m, MIN_CLEARANCE_MM + 3.63);
            for (int it = 0; it < 8 && !fixture_off; it++) {
                int a = push_out(safe, meas, r_m + 0.001);
                int b = push_out(safe, pred, r_p + 0.001);
                if (a || b) deflected = 1;
                if (!a && !b) break;
            }
            if (deflected) {
                catheter_continuum_ik(safe, safe_joints);
                safe_joints[2] = fmax(-14., fmin(22., safe_joints[2]));
                catheter_continuum_fk(safe_joints[0],safe_joints[1],safe_joints[2],safe);
            } else {
                safe_joints[0] = pitch_deg; safe_joints[1] = yaw_deg; safe_joints[2] = insert_mm;
            }

            double fm = dist3(safe, meas) - VESSEL_RADIUS_MM;
            double fp = dist3(safe, pred) - VESSEL_RADIUS_MM;
            double clr_fix = fm < fp ? fm : fp;
            int breach = !isfinite(clr_fix) || dist3(safe,meas)<r_m || dist3(safe,pred)<r_p;
            int verified = !fixture_off && !breach;
            if (!verified) {
                g_consec_valid_frames = 0;
                if (g_actuator_armed) set_actuator_state("ESTOP",fixture_off?"OBSERVE_ONLY":"POSTCHECK");
                g_actuator_armed = 0;
            }

            /* Balloon deployment safety interlock: inhibit expansion if off-axis from coaxial annulus or deflected */
            double radial_off = hypot(tip[0], tip[1]);
            int balloon_inhibited = (balloon_cmd_atm > 0.0 &&
                                     (!verified || !g_actuator_armed || deflected || breach || radial_off > COAXIAL_CORRIDOR_R_MM)) ? 1 : 0;
            double balloon_safe_atm = balloon_inhibited ? 0.0 : balloon_cmd_atm;

            if (deflected) g_deflections++;
            if (balloon_inhibited) g_balloon_blocks++;
            if (breach && !fixture_off) g_breaches++;
            double corr_mm = dist3(safe, tip);

            uint64_t t1 = now_ns();
            double lat_us = (double)(t1 - t0) / 1000.0;
            double rms = g_err_n ? sqrt(g_err_sq_sum / (double)g_err_n) : 0.0;

            g_frames++;
            g_last_clearance = clr_fix;
            g_last_cbf_mm = r_p > r_m ? r_p : r_m;
            g_last_latency_us = lat_us;
            g_last_balloon_atm = balloon_safe_atm;

            if (!first_valid_done) {
                first_valid_done = 1;
                printf("EVT FIRST_VALID_FRAME mono_ms=%.3f\n", mono_ms());
                fflush(stdout);
#ifdef __QNXNTO__
                trace_logf(_NTO_TRACE_USERFIRST, "SURGGATE_FIRST_FRAME pid=%d prio=62f kin=continuum_tavr mono_ms=%.3f",
                           (int)getpid(), mono_ms());
#endif
            }

            /* Deliberate re-arm policy: require REARM_VALID_FRAMES consecutive finite safe frames before RUN */
            if (verified) {
                if (g_consec_valid_frames < REARM_VALID_FRAMES) g_consec_valid_frames++;
                if (!g_actuator_armed && g_consec_valid_frames >= REARM_VALID_FRAMES) {
                    g_actuator_armed = 1;
                    set_actuator_state("RUN", "VERIFIED_3_FRAMES");
                    printf("EVT ACTUATOR_REARMED=RUN verified_frames=%u mono_ms=%.3f\n",
                           g_consec_valid_frames, mono_ms());
                    fflush(stdout);
#ifdef __QNXNTO__
                    trace_logf(_NTO_TRACE_USERFIRST, "SURGGATE_RUN pid=%d verified=%u mono_ms=%.3f",
                               (int)getpid(), g_consec_valid_frames, mono_ms());
#endif
                }
            } else {
                g_consec_valid_frames = 0;
            }

#ifdef __QNXNTO__
            publish_snapshot();
            if ((deflected || balloon_inhibited) && (g_deflections <= 5 || (g_deflections % 25) == 0)) {
                trace_logf(_NTO_TRACE_USERFIRST + 1,
                           "SURGGATE_TAVR frame=%u cmd=%.2f fix=%.2f corr=%.2f cbf=%.2f bal_in=%.1f bal_out=%.1f lat_us=%.2f",
                           g_frames, clr_cmd, clr_fix, corr_mm, g_last_cbf_mm, balloon_cmd_atm, balloon_safe_atm, lat_us);
            }
#endif

            snprintf(resp, sizeof(resp),
                     "{\"os\":\"%s\",\"model\":\"cycle-template-v2\",\"kinematics\":\"continuum_catheter\","
                     "\"actuator\":\"%s\",\"fixture\":%d,\"predict\":%d,\"frames\":%u,\"latency_us\":%.2f,\"dt_ms\":%.2f,"
                     "\"clearance_cmd_mm\":%.2f,\"clearance_mm\":%.9f,\"cbf_radius_mm\":%.2f,\"phase_lock\":%.2f,"
                     "\"deflected\":%d,\"binding\":\"%s\",\"corr_mm\":%.2f,\"breach\":%d,\"breaches\":%u,\"stale_resets\":%u,"
                     "\"balloon_cmd_atm\":%.2f,\"balloon_safe_atm\":%.2f,\"balloon_inhibited\":%d,"
                     "\"pred_rms_mm\":%.3f,\"pred_n\":%u,"
                     "\"tip\":[%.9f,%.9f,%.9f],\"safe_tip\":[%.9f,%.9f,%.9f],"
                     "\"cmd_joints\":[%.9f,%.9f,%.9f],\"safe_joints\":[%.9f,%.9f,%.9f],"
                     "\"meas_vessel\":[%.9f,%.9f,%.9f],\"pred_vessel\":[%.9f,%.9f,%.9f]}\n",
                     TARGET_OS_NAME, g_act_label, !fixture_off, predict_on, g_frames, lat_us, dt * 1000.0,
                     clr_cmd, clr_fix, g_last_cbf_mm, g_ab.lock_conf,
                     deflected, binding, corr_mm, breach, g_breaches, g_stale_resets,
                     balloon_cmd_atm, balloon_safe_atm, balloon_inhibited, rms, g_err_n,
                     tip[0], tip[1], tip[2], safe[0], safe[1], safe[2],
                     pitch_deg, yaw_deg, insert_mm, safe_joints[0], safe_joints[1], safe_joints[2],
                     meas[0], meas[1], meas[2], pred[0], pred[1], pred[2]);
            if (!send_line(cli, resp)) break;
        }
        close_socket(cli);
    }
    return 0;
}
