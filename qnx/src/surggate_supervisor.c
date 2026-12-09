/*
 * SurgGate-RT process supervisor (QNX 8.0 / Linux).
 *
 *  - Supervises the controller, captures its stdout through a pipe into a ring buffer, and republishes it.
 *  - Drives a SIMULATED actuator state file (/tmp/actuator_state): ESTOP on start and the instant the
 *    controller's exit is detected; the controller writes RUN after its first valid frame.
 *  - Logs every transition as "EVT <name> ... mono_ms=<CLOCK_MONOTONIC ms>".
 *  - Control port (default 18950, bound to the QEMU forward only, a DEMO/TEST hook, not part of any safety path):
 *        "KILL"   -> log FAULT_INJECT and SIGKILL the controller
 *        "STATUS" -> JSON: actuator state, last fault timeline (ms since injection), recent console lines
 *
 * This is process supervision and a simulated safe-state flag, not a hardware safety relay.
 */
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#ifdef __QNXNTO__
#include <sys/trace.h>
#endif

#define RING 40
#define LINE 220

static char g_ring[RING][LINE];
static int g_ring_n = 0;
static pthread_mutex_t g_mx = PTHREAD_MUTEX_INITIALIZER;
static volatile pid_t g_child = 0;
static double g_t_inject = -1, g_t_detect = -1, g_t_estop = -1, g_t_respawn = -1, g_t_first_valid = -1, g_t_ready = -1;

static double mono_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1e3 + (double)ts.tv_nsec / 1e6;
}

static void actuator_state(const char *s) {
    FILE *f = fopen("/tmp/actuator_state", "w");
    if (f) { fprintf(f, "%s\n", s); fclose(f); }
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

/* Reads the controller's stdout pipe line by line, republishes it, and notes first-valid-frame time. */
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
            if (strstr(acc, "EVT FIRST_VALID_FRAME") && sscanf(strstr(acc, "mono_ms="), "mono_ms=%lf", &t) == 1) g_t_first_valid = t;
            if (strstr(acc, "EVT CONTROLLER_START") && sscanf(strstr(acc, "mono_ms="), "mono_ms=%lf", &t) == 1) g_t_ready = t;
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
    static char out[12000];
    for (;;) {
        int cli = accept(srv, NULL, NULL);
        if (cli < 0) continue;
        struct timeval tv = {.tv_sec = 0, .tv_usec = 300000};
        setsockopt(cli, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
        char cmd[64] = {0};
        recv(cli, cmd, sizeof(cmd) - 1, 0);
        if (strncmp(cmd, "KILL", 4) == 0) {
            pid_t p = g_child;
            if (p > 0) {
                g_t_inject = mono_ms();
                g_t_detect = g_t_estop = g_t_respawn = -1;
                g_t_first_valid = -1;
                g_t_ready = -1;
                slog("EVT FAULT_INJECT sig=9 mono_ms=%.3f", g_t_inject);
                kill(p, SIGKILL);
                snprintf(out, sizeof(out), "{\"ok\":true,\"t_inject_mono_ms\":%.3f}\n", g_t_inject);
            } else {
                snprintf(out, sizeof(out), "{\"ok\":false,\"error\":\"no controller running\"}\n");
            }
            send(cli, out, strlen(out), 0);
        } else {
            char act[16] = "?";
            FILE *f = fopen("/tmp/actuator_state", "r");
            if (f) { if (fscanf(f, "%15s", act) != 1) strcpy(act, "?"); fclose(f); }
            size_t o = (size_t)snprintf(out, sizeof(out), "{\"actuator\":\"%s\",\"pid\":%d,\"mono_now_ms\":%.3f,", act, (int)g_child, mono_ms());
            if (g_t_inject > 0) {
                double rec = (g_t_first_valid > g_t_inject) ? g_t_first_valid - g_t_inject : -1.0;
                o += (size_t)snprintf(out + o, sizeof(out) - o,
                                      "\"fault\":{\"detect_ms\":%.3f,\"estop_ms\":%.3f,\"respawn_ms\":%.3f,\"ready_ms\":%.3f,\"first_valid_ms\":%.3f,\"recovery_ms\":%.3f},",
                                      g_t_detect > 0 ? g_t_detect - g_t_inject : -1.0, g_t_estop > 0 ? g_t_estop - g_t_inject : -1.0,
                                      g_t_respawn > 0 ? g_t_respawn - g_t_inject : -1.0, (g_t_ready > g_t_inject) ? g_t_ready - g_t_inject : -1.0,
                                      rec >= 0 ? rec : -1.0, rec);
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

    actuator_state("ESTOP");
    slog("EVT SUPERVISOR_START mono_ms=%.3f actuator=ESTOP", mono_ms());
    pthread_t th;
    pthread_create(&th, NULL, control_thread, (void *)(long)ctl_port);

    for (;;) {
        int fds[2];
        if (pipe(fds) != 0) { perror("pipe"); return 1; }
        pid_t pid = fork();
        if (pid == 0) {
            dup2(fds[1], 1);
            dup2(fds[1], 2);
            close(fds[0]);
            close(fds[1]);
            execl(bin, bin, port, (char *)NULL);
            _exit(127);
        }
        close(fds[1]);
        g_child = pid;
        pthread_t rd;
        pthread_create(&rd, NULL, reader_thread, (void *)(long)fds[0]);
        pthread_detach(rd);
        slog("EVT SPAWNED pid=%d mono_ms=%.3f", (int)pid, mono_ms());

        int status = 0;
        while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {
        }
        g_child = 0;
        double t_detect = mono_ms();
        if (g_t_inject > 0 && g_t_detect < 0) g_t_detect = t_detect;
        actuator_state("ESTOP");
        restarts++;
        if (WIFSIGNALED(status))
            slog("EVT EXIT_DETECTED sig=%d mono_ms=%.3f", WTERMSIG(status), t_detect);
        else
            slog("EVT EXIT_DETECTED code=%d mono_ms=%.3f", WEXITSTATUS(status), t_detect);
        double t_es = mono_ms();
        if (g_t_inject > 0 && g_t_estop < 0) g_t_estop = t_es;
        slog("EVT ACTUATOR_STATE=ESTOP mono_ms=%.3f", t_es);
        usleep(50000); /* deliberate 50 ms settle before respawn */
        double t_rs = mono_ms();
        if (g_t_inject > 0 && g_t_respawn < 0) g_t_respawn = t_rs;
        slog("EVT RESPAWN n=%d mono_ms=%.3f", restarts, t_rs);
    }
    return 0;
}
