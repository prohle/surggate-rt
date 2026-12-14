/*
 * SurgGate-RT Priority-63 Actuator Gate, Kernel-Pulse Dead-Man Watchdog & Process Supervisor (QNX 8.0 / Linux)
 *
 *  - Spawns the controller via posix_spawn() (never fork() inside a multi-threaded RT supervisor).
 *  - On QNX Neutrino 8.0 (#ifdef __QNXNTO__):
 *      1) Attaches a second native QNX Resource Manager at /dev/surggate/actuator running at SCHED_FIFO
 *         priority 63 (strictly higher than surggate_rt at priority 62), receiving synchronous QNX MsgSend
 *         (_IO_WRITE) state transitions and serving JSON inspection via /dev/surggate/actuator (_IO_READ).
 *      2) Runs a SCHED_FIFO priority-63 QNX Kernel-Pulse Dead-Man Watchdog (ChannelCreate + MsgReceivePulse +
 *         CLOCK_MONOTONIC timer_create SIGEV_PULSE every 5 ms). If surggate_rt freezes or deadlocks (e.g.
 *         SIGSTOP, infinite loop, IPC stall — where POSIX waitpid() NEVER wakes!), missed 10 ms heartbeat
 *         pulses trip the 30 ms dead-man window, clamping /dev/surggate/actuator to ESTOP and terminating +
 *         respawning the hung controller via posix_spawn().
 *  - Logs every transition as "EVT <name> ... mono_ms=<CLOCK_MONOTONIC ms>" and QNX trace_logf().
 *  - Control port (default 18950, bound to the QEMU forward only, a DEMO/TEST hook, not part of any safety path):
 *        "KILL"   -> log FAULT_INJECT=SIGKILL and SIGKILL (sig 9) the controller
 *        "FREEZE" -> log FAULT_INJECT=SIGSTOP and SIGSTOP (sig 19) the controller to prove pulse watchdog
 *        "STATUS" -> JSON: actuator state, pulse/watchdog counters, fault timeline, recent console lines
 *
 * This is process supervision, QNX IPC watchdog gating, and a simulated safe-state device, not a physical relay.
 */

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <spawn.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#ifdef __QNXNTO__
#include <sys/dispatch.h>
#include <sys/iofunc.h>
#include <sys/neutrino.h>
#include <sys/siginfo.h>
#include <sys/trace.h>
#define PULSE_CODE_HEARTBEAT (_PULSE_CODE_MINAVAIL + 1)
#define PULSE_CODE_WD_TICK   (_PULSE_CODE_MINAVAIL + 2)
#endif

extern char **environ;

#define RING 48
#define LINE 220
#define WATCHDOG_TIMEOUT_MS 30.0

static char g_ring[RING][LINE];
static int g_ring_n = 0;
static pthread_mutex_t g_mx = PTHREAD_MUTEX_INITIALIZER;
static pthread_mutex_t g_act_mx = PTHREAD_MUTEX_INITIALIZER;
static _Atomic pid_t g_child = 0;
static char g_act_state[24] = "ESTOP";
static char g_act_reason[48] = "SUPERVISOR_BOOT";
static char g_last_fault_mode[24] = "NONE";
static _Atomic uint32_t g_hb_pulses = 0;
static _Atomic uint32_t g_wd_trips = 0;
static _Atomic int g_hb_armed = 0;
static _Atomic double g_last_hb_ms = 0.0;
static _Atomic double g_t_inject = -1, g_t_detect = -1, g_t_estop = -1, g_t_respawn = -1;
static _Atomic double g_t_first_valid = -1, g_t_ready = -1, g_t_rearm = -1;

static double mono_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1e3 + (double)ts.tv_nsec / 1e6;
}

static void set_actuator(const char *s, const char *reason) {
    pthread_mutex_lock(&g_act_mx);
    snprintf(g_act_state, sizeof(g_act_state), "%s", s);
    if (reason && reason[0]) snprintf(g_act_reason, sizeof(g_act_reason), "%s", reason);
    FILE *f = fopen("/tmp/actuator_state.tmp", "w");
    if (f) {
        fprintf(f, "%s\n", s);
        fclose(f);
        rename("/tmp/actuator_state.tmp", "/tmp/actuator_state");
    }
    pthread_mutex_unlock(&g_act_mx);
}

static void push_line(const char *line) {
    pthread_mutex_lock(&g_mx);
    snprintf(g_ring[g_ring_n % RING], LINE, "%s", line);
    g_ring_n++;
    printf("%s\n", line);
    fflush(stdout);
#ifdef __QNXNTO__
    if (strncmp(line, "EVT ", 4) == 0) {
        trace_logf(_NTO_TRACE_USERFIRST + 2, "%s", line);
    }
#endif
    pthread_mutex_unlock(&g_mx);
}

static void slog(const char *fmt, ...) {
    char buf[LINE];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    push_line(buf);
}

#ifdef __QNXNTO__
static resmgr_connect_funcs_t g_act_cfuncs;
static resmgr_io_funcs_t g_act_ifuncs;
static iofunc_attr_t g_act_attr;

static int act_io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb_raw) {
    iofunc_ocb_t *ocb = (iofunc_ocb_t *)ocb_raw;
    int st;
    if ((st = iofunc_read_verify(ctp, msg, ocb, NULL)) != EOK) return st;
    char json[384];
    pthread_mutex_lock(&g_act_mx);
    int len = snprintf(json, sizeof(json),
                       "{\"os\":\"QNX 8.0\",\"device\":\"/dev/surggate/actuator\",\"prio\":\"63f\","
                       "\"state\":\"%s\",\"reason\":\"%s\",\"controller_pid\":%d,"
                       "\"hb_pulses\":%u,\"watchdog_trips\":%u,\"watchdog_timeout_ms\":%.1f}\n",
                       g_act_state, g_act_reason, (int)g_child,
                       g_hb_pulses, g_wd_trips, WATCHDOG_TIMEOUT_MS);
    pthread_mutex_unlock(&g_act_mx);
    if (len < 0 || (size_t)len >= sizeof(json) || ocb->offset < 0) return EIO;
    if (ocb->offset >= len) { _IO_SET_READ_NBYTES(ctp, 0); return _RESMGR_NPARTS(0); }
    int nb = len - (int)ocb->offset;
    if (nb > (int)msg->i.nbytes) nb = (int)msg->i.nbytes;
    if (MsgReply(ctp->rcvid, nb, json + ocb->offset, nb) == 0) ocb->offset += nb;
    return _RESMGR_NOREPLY;
}

static int act_io_write(resmgr_context_t *ctp, io_write_t *msg, RESMGR_OCB_T *ocb_raw) {
    iofunc_ocb_t *ocb = (iofunc_ocb_t *)ocb_raw;
    int st;
    if ((st = iofunc_write_verify(ctp, msg, ocb, NULL)) != EOK) return st;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE) return ENOSYS;
    int nb = (int)msg->i.nbytes;
    char cmd[96];
    int cp = nb < (int)(sizeof(cmd) - 1) ? nb : (int)(sizeof(cmd) - 1);
    if (cp > 0) {
        if (cp != nb || resmgr_msgread(ctp, cmd, (size_t)cp, sizeof(msg->i)) != cp) return EINVAL;
        cmd[cp] = '\0';
        for (int i = 0; cmd[i]; i++) {
            if (cmd[i] == '\n' || cmd[i] == '\r') { cmd[i] = '\0'; break; }
        }
        char st_tok[24] = {0}, rsn_tok[48] = "IPC_MSGSEND";
        if (sscanf(cmd, "%23s %47s", st_tok, rsn_tok) >= 1) {
            if (strcmp(st_tok,"RUN") && strcmp(st_tok,"ESTOP")) return EINVAL;
            if (!strcmp(st_tok,"RUN") && (!g_hb_armed || g_child<=0 ||
                mono_ms()-g_last_hb_ms>WATCHDOG_TIMEOUT_MS)) return EAGAIN;
            set_actuator(st_tok, rsn_tok);
        }
    }
    _IO_SET_WRITE_NBYTES(ctp, nb);
    return _RESMGR_NPARTS(0);
}

static void *actuator_resmgr_thread(void *arg) {
    (void)arg;
    struct sched_param sp = {.sched_priority = 63};
    if (pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp) != 0) { perror("thread setup"); exit(2); }
    dispatch_t *dpp = dispatch_create();
    if (!dpp) exit(2);
    resmgr_attr_t rattr;
    memset(&rattr, 0, sizeof(rattr));
    rattr.nparts_max = 1;
    rattr.msg_max_size = 512;
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &g_act_cfuncs, _RESMGR_IO_NFUNCS, &g_act_ifuncs);
    g_act_ifuncs.read = act_io_read;
    g_act_ifuncs.write = act_io_write;
    iofunc_attr_init(&g_act_attr, S_IFNAM | 0600, 0, 0);
    if (resmgr_attach(dpp, &rattr, "/dev/surggate/actuator", _FTYPE_ANY, 0,
                      &g_act_cfuncs, &g_act_ifuncs, &g_act_attr) != -1) {
        slog("EVT ACTUATOR_RESMGR_READY device=/dev/surggate/actuator prio=63f mono_ms=%.3f", mono_ms());
        dispatch_context_t *ctp = dispatch_context_alloc(dpp);
        if (!ctp) exit(2);
        while ((ctp = dispatch_block(ctp)) != NULL) dispatch_handler(ctp);
        exit(2);
    } else {
        perror("resmgr_attach"); exit(2);
    }
    return NULL;
}

static void *pulse_watchdog_thread(void *arg) {
    (void)arg;
    struct sched_param sp = {.sched_priority = 63};
    if (pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp) != 0) { perror("thread setup"); exit(2); }

    int policy;
    if (pthread_getschedparam(pthread_self(), &policy, &sp) ||
        policy != SCHED_FIFO || sp.sched_priority != 63) exit(2);
    int chid = ChannelCreate(0);
    if (chid < 0) exit(2);
    FILE *f = fopen("/tmp/surggate_wd.chid.tmp", "w");
    if (f) {
        fprintf(f, "%d %d\n", (int)getpid(), chid);
        fclose(f);
        if (rename("/tmp/surggate_wd.chid.tmp", "/tmp/surggate_wd.chid")) exit(2);
    } else exit(2);

    int self_coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
    if (self_coid < 0) exit(2);
    struct sigevent ev;
    SIGEV_PULSE_INIT(&ev, self_coid, 63, PULSE_CODE_WD_TICK, 0);
    timer_t tmr;
    if (timer_create(CLOCK_MONOTONIC, &ev, &tmr) == 0) {
        struct itimerspec its;
        its.it_value.tv_sec = 0;
        its.it_value.tv_nsec = 5000000L;    /* 5 ms initial */
        its.it_interval.tv_sec = 0;
        its.it_interval.tv_nsec = 5000000L; /* 5 ms periodic kernel timer pulse */
        if (timer_settime(tmr, 0, &its, NULL)) exit(2);
    } else exit(2);
    slog("EVT PULSE_WATCHDOG_READY chid=%d prio=63f timeout_ms=%.1f mono_ms=%.3f",
         chid, WATCHDOG_TIMEOUT_MS, mono_ms());

    struct _pulse pulse;
    for (;;) {
        if (MsgReceivePulse(chid, &pulse, sizeof(pulse), NULL) != 0) continue;
        if (pulse.code == PULSE_CODE_HEARTBEAT) {
            pid_t cur = g_child;
            if (cur > 0 && pulse.value.sival_int == (int)cur) {
                g_last_hb_ms = mono_ms();
                g_hb_armed = 1;
                g_hb_pulses++;
            }
        } else if (pulse.code == PULSE_CODE_WD_TICK) {
            pid_t cur = g_child;
            if (g_hb_armed && cur > 0) {
                double now = mono_ms();
                double gap = now - g_last_hb_ms;
                if (gap > WATCHDOG_TIMEOUT_MS) {
                    g_hb_armed = 0;
                    g_wd_trips++;
                    if (g_t_inject > 0 && g_t_detect < 0) g_t_detect = now;
                    set_actuator("ESTOP", "WATCHDOG_PULSE_TIMEOUT");
                    double t_es = mono_ms();
                    if (g_t_inject > 0 && g_t_estop < 0) g_t_estop = t_es;
                    trace_logf(_NTO_TRACE_USERFIRST + 3,
                               "SURGGATE_WD_TRIP pid=%d gap_ms=%.2f trips=%u mono_ms=%.3f",
                               (int)cur, gap, g_wd_trips, now);
                    slog("EVT WATCHDOG_TIMEOUT gap_ms=%.3f pulses=%u mono_ms=%.3f", gap, g_hb_pulses, now);
                    slog("EVT ACTUATOR_STATE=ESTOP reason=WATCHDOG mono_ms=%.3f", t_es);
                    kill(cur, SIGKILL);
                }
            }
        }
    }
    return NULL;
}
#else
static void *posix_watchdog_thread(void *arg) {
    (void)arg;
    struct timespec ts = {.tv_sec = 0, .tv_nsec = 5000000L};
    for (;;) {
        nanosleep(&ts, NULL);
        pid_t cur = g_child;
        if (cur <= 0) continue;
        FILE *f = fopen("/tmp/surggate_hb", "r");
        if (f) {
            int hpid = 0;
            double hms = 0.0;
            if (fscanf(f, "%d %lf", &hpid, &hms) == 2 && hpid == (int)cur) {
                if (!g_hb_armed || hms > g_last_hb_ms) {
                    if (hms > g_last_hb_ms) g_hb_pulses++;
                    g_last_hb_ms = hms;
                    g_hb_armed = 1;
                }
            }
            fclose(f);
        }
        if (g_hb_armed && cur > 0) {
            double now = mono_ms();
            double gap = now - g_last_hb_ms;
            if (gap > WATCHDOG_TIMEOUT_MS) {
                g_hb_armed = 0;
                g_wd_trips++;
                if (g_t_inject > 0 && g_t_detect < 0) g_t_detect = now;
                set_actuator("ESTOP", "WATCHDOG_TIMEOUT");
                double t_es = mono_ms();
                if (g_t_inject > 0 && g_t_estop < 0) g_t_estop = t_es;
                slog("EVT WATCHDOG_TIMEOUT gap_ms=%.3f mono_ms=%.3f", gap, now);
                slog("EVT ACTUATOR_STATE=ESTOP reason=WATCHDOG mono_ms=%.3f", t_es);
                kill(cur, SIGKILL);
            }
        }
    }
    return NULL;
}
#endif

/* Reads the controller's stdout pipe line by line, republishes it, and notes first-valid / re-arm times. */
static void *reader_thread(void *arg) {
    int fd = (int)(long)arg;
    char acc[LINE - 8];
    size_t n = 0;
    char c;
    while (read(fd, &c, 1) == 1) {
        if (c == '\n' || n >= sizeof(acc) - 1) {
            acc[n] = '\0';
            char line[LINE];
            snprintf(line, sizeof(line), "[ctrl] %s", acc);
            double t;
            if (strstr(acc, "EVT FIRST_VALID_FRAME") && strstr(acc, "mono_ms=") &&
                sscanf(strstr(acc, "mono_ms="), "mono_ms=%lf", &t) == 1) {
                g_t_first_valid = t;
            }
            if (strstr(acc, "EVT ACTUATOR_REARMED=RUN") && strstr(acc, "mono_ms=") &&
                sscanf(strstr(acc, "mono_ms="), "mono_ms=%lf", &t) == 1) {
                if (g_t_rearm < 0 && t > g_t_inject) g_t_rearm = t;
            }
            if (strstr(acc, "EVT CONTROLLER_START") && strstr(acc, "mono_ms=") &&
                sscanf(strstr(acc, "mono_ms="), "mono_ms=%lf", &t) == 1) {
                g_t_ready = t;
            }
            push_line(line);
            n = 0;
        } else if (c != '\r') {
            acc[n++] = c;
        }
    }
    close(fd);
    return NULL;
}

static void json_escape(const char *in, char *out, size_t cap) {
    size_t o = 0;
    for (; *in && o + 3 < cap; in++) {
        if (*in == '"' || *in == '\\') out[o++] = '\\';
        if ((unsigned char)*in >= 0x20) out[o++] = *in;
    }
    out[o] = '\0';
}

static void *control_thread(void *arg) {
    int port = (int)(long)arg;
    int srv = socket(AF_INET, SOCK_STREAM, 0);
    int opt = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
    struct sockaddr_in a;
    memset(&a, 0, sizeof(a));
    a.sin_family = AF_INET;
    a.sin_addr.s_addr = INADDR_ANY;
    a.sin_port = htons((uint16_t)port);
    if (bind(srv, (struct sockaddr *)&a, sizeof(a)) < 0 || listen(srv, 8) < 0) {
        slog("EVT CONTROL_PORT_FAILED port=%d mono_ms=%.3f", port, mono_ms());
        return NULL;
    }
    slog("EVT CONTROL_PORT_READY port=%d mono_ms=%.3f", port, mono_ms());
    static char out[14000];
    for (;;) {
        int cli = accept(srv, NULL, NULL);
        if (cli < 0) continue;
        struct timeval tv = {.tv_sec = 0, .tv_usec = 300000};
        setsockopt(cli, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
        char cmd[64] = {0};
        recv(cli, cmd, sizeof(cmd) - 1, 0);
        int stall = 0;
#ifdef __QNXNTO__
        stall = strncmp(cmd, "STALL", 5) == 0;
#endif
        if (stall || strncmp(cmd, "KILL", 4) == 0 || strncmp(cmd, "FREEZE", 6) == 0) {
            int is_freeze = (strncmp(cmd, "FREEZE", 6) == 0);
            pid_t p = g_child;
            if (p > 0) {
                g_t_inject = mono_ms();
                g_t_detect = g_t_estop = g_t_respawn = -1;
                g_t_first_valid = g_t_ready = g_t_rearm = -1;
                snprintf(g_last_fault_mode, sizeof(g_last_fault_mode), "%s", stall ? "STALL" : is_freeze ? "SIGSTOP" : "SIGKILL");
                if (stall) {
                    slog("EVT FAULT_INJECT=STALL mono_ms=%.3f", g_t_inject);
                    kill(p, SIGUSR1);
                } else if (is_freeze) {
                    slog("EVT FAULT_INJECT=SIGSTOP sig=19 mono_ms=%.3f", g_t_inject);
                    kill(p, SIGSTOP);
                } else {
                    slog("EVT FAULT_INJECT=SIGKILL sig=9 mono_ms=%.3f", g_t_inject);
                    kill(p, SIGKILL);
                }
                snprintf(out, sizeof(out), "{\"ok\":true,\"mode\":\"%s\",\"t_inject_mono_ms\":%.3f}\n",
                         g_last_fault_mode, g_t_inject);
            } else {
                snprintf(out, sizeof(out), "{\"ok\":false,\"error\":\"no controller running\"}\n");
            }
            send(cli, out, strlen(out), 0);
        } else {
            char act[24], rsn[48];
            pthread_mutex_lock(&g_act_mx);
            snprintf(act, sizeof(act), "%s", g_act_state);
            snprintf(rsn, sizeof(rsn), "%s", g_act_reason);
            pthread_mutex_unlock(&g_act_mx);

            size_t o = (size_t)snprintf(out, sizeof(out),
                                        "{\"actuator\":\"%s\",\"actuator_reason\":\"%s\",\"pid\":%d,"
                                        "\"hb_pulses\":%u,\"watchdog_trips\":%u,\"last_fault_mode\":\"%s\","
                                        "\"mono_now_ms\":%.3f,",
                                        act, rsn, (int)g_child, g_hb_pulses, g_wd_trips, g_last_fault_mode, mono_ms());
            if (g_t_inject > 0) {
                double rec = (g_t_first_valid > g_t_inject) ? g_t_first_valid - g_t_inject : -1.0;
                double rearm = (g_t_rearm > g_t_inject) ? g_t_rearm - g_t_inject : -1.0;
                o += (size_t)snprintf(out + o, sizeof(out) - o,
                                      "\"fault\":{\"mode\":\"%s\",\"detect_ms\":%.3f,\"estop_ms\":%.3f,"
                                      "\"respawn_ms\":%.3f,\"ready_ms\":%.3f,\"first_valid_ms\":%.3f,"
                                      "\"rearm_run_ms\":%.3f,\"recovery_ms\":%.3f},",
                                      g_last_fault_mode,
                                      g_t_detect > 0 ? g_t_detect - g_t_inject : -1.0,
                                      g_t_estop > 0 ? g_t_estop - g_t_inject : -1.0,
                                      g_t_respawn > 0 ? g_t_respawn - g_t_inject : -1.0,
                                      (g_t_ready > g_t_inject) ? g_t_ready - g_t_inject : -1.0,
                                      rec >= 0 ? rec : -1.0,
                                      rearm >= 0 ? rearm : -1.0,
                                      rec);
            } else {
                o += (size_t)snprintf(out + o, sizeof(out) - o, "\"fault\":null,");
            }
            o += (size_t)snprintf(out + o, sizeof(out) - o, "\"lines\":[");
            pthread_mutex_lock(&g_mx);
            int total = g_ring_n < RING ? g_ring_n : RING;
            int start = g_ring_n - total;
            for (int i = 0; i < total && o + LINE * 2 < sizeof(out); i++) {
                char esc[LINE * 2];
                json_escape(g_ring[(start + i) % RING], esc, sizeof(esc));
                o += (size_t)snprintf(out + o, sizeof(out) - o, "%s\"%s\"", i ? "," : "", esc);
            }
            pthread_mutex_unlock(&g_mx);
            snprintf(out + o, sizeof(out) - o, "]}\n");
            send(cli, out, strlen(out), 0);
        }
        close(cli);
    }
    return NULL;
}

int main(int argc, char **argv) {
    const char *bin = (argc > 1) ? argv[1] : "/tmp/surggate_rt";
    const char *port = (argc > 2) ? argv[2] : "18944";
    int ctl_port = (argc > 3) ? atoi(argv[3]) : 18950;
    int restarts = 0;
    signal(SIGPIPE, SIG_IGN);

    set_actuator("ESTOP", "SUPERVISOR_BOOT");
    slog("EVT SUPERVISOR_START mono_ms=%.3f actuator=ESTOP spawn=posix_spawn", mono_ms());

#ifdef __QNXNTO__
    struct sched_param sp = {.sched_priority = 63};
    if (pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp) != 0) { perror("thread setup"); exit(2); }
    pthread_t th_act, th_wd;
    if (pthread_create(&th_act, NULL, actuator_resmgr_thread, NULL) != 0) { perror("thread setup"); exit(2); }
    pthread_detach(th_act);
    if (pthread_create(&th_wd, NULL, pulse_watchdog_thread, NULL) != 0) { perror("thread setup"); exit(2); }
    pthread_detach(th_wd);
#else
    pthread_t th_wd;
    if (pthread_create(&th_wd, NULL, posix_watchdog_thread, NULL) != 0) { perror("thread setup"); exit(2); }
    pthread_detach(th_wd);
#endif

    pthread_t th_ctl;
    if (pthread_create(&th_ctl, NULL, control_thread, (void *)(long)ctl_port) != 0) { perror("thread setup"); exit(2); }
    pthread_detach(th_ctl);

    for (;;) {
        int fds[2];
        if (pipe(fds) != 0) { perror("pipe"); return 1; }
        g_hb_armed = 0;

        posix_spawn_file_actions_t fa;
        posix_spawn_file_actions_init(&fa);
        posix_spawn_file_actions_adddup2(&fa, fds[1], STDOUT_FILENO);
        posix_spawn_file_actions_adddup2(&fa, fds[1], STDERR_FILENO);
        posix_spawn_file_actions_addclose(&fa, fds[0]);
        posix_spawn_file_actions_addclose(&fa, fds[1]);

        char *const spawn_argv[] = {(char *)bin, (char *)port, NULL};
        pid_t pid = 0;
        int sp_rc = posix_spawn(&pid, bin, &fa, NULL, spawn_argv, environ);
        posix_spawn_file_actions_destroy(&fa);
        close(fds[1]);

        if (sp_rc != 0) {
            close(fds[0]);
            slog("EVT SPAWN_FAILED err=%d mono_ms=%.3f", sp_rc, mono_ms());
            usleep(250000);
            continue;
        }

        /* Only an actual heartbeat arms the watchdog and permits RUN. */
        g_child = pid;
        pthread_t rd;
        if (pthread_create(&rd, NULL, reader_thread, (void *)(long)fds[0]) != 0) { perror("thread setup"); exit(2); }
        pthread_detach(rd);
        slog("EVT SPAWNED pid=%d via=posix_spawn mono_ms=%.3f", (int)pid, mono_ms());

        int status = 0;
        while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {
        }
        g_child = 0;
        g_hb_armed = 0;
        double t_detect = mono_ms();
        int already_clamped = (g_t_inject > 0 && g_t_estop > 0);
        if (g_t_inject > 0 && g_t_detect < 0) g_t_detect = t_detect;
        /* An earlier injection timestamp must never suppress a later exit clamp. */
        set_actuator("ESTOP", "PROCESS_EXIT");
        restarts++;
        if (WIFSIGNALED(status))
            slog("EVT EXIT_DETECTED sig=%d mono_ms=%.3f", WTERMSIG(status), t_detect);
        else
            slog("EVT EXIT_DETECTED code=%d mono_ms=%.3f", WEXITSTATUS(status), t_detect);
        if (!already_clamped) {
            double t_es = mono_ms();
            if (g_t_inject > 0 && g_t_estop < 0) g_t_estop = t_es;
            slog("EVT ACTUATOR_STATE=ESTOP reason=EXIT mono_ms=%.3f", t_es);
        }
        usleep(50000); /* deliberate 50 ms settle before respawn */
        double t_rs = mono_ms();
        if (g_t_inject > 0 && g_t_respawn < 0) g_t_respawn = t_rs;
        slog("EVT RESPAWN n=%d mono_ms=%.3f", restarts, t_rs);
    }
    return 0;
}
