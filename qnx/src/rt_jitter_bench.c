/*
 * Periodic wake-up jitter benchmark (1 kHz target) under CPU contention.
 * Same C source for QNX 8.0 (qcc) and Linux (gcc). This measures SCHEDULING behaviour of the
 * tested configuration, NOT arithmetic speed and NOT an end-to-end surgical-control latency.
 *
 * usage: rt_jitter_bench <samples> <hogs> <fifo|default> <config_name> <environment>
 *   fifo    : measuring thread runs SCHED_FIFO prio 62 (QNX hogs run SCHED_RR prio 15)
 *   default : measuring thread keeps the OS default scheduling class and priority
 * Output: one JSON object (stored by the runner as an artifact under benchmarks/results/).
 */
#include <math.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#ifdef __QNXNTO__
#include <sys/neutrino.h>
#include <sys/syspage.h>
#define OS_NAME "QNX 8.0"
#else
#define OS_NAME "Linux"
#endif

#define PERIOD_NS 1000000L

static volatile int g_run = 1;
static int g_fifo = 0;

static void *cpu_hog(void *arg) {
    (void)arg;
#ifdef __QNXNTO__
    if (g_fifo) {
        struct sched_param sp = {.sched_priority = 15};
        pthread_setschedparam(pthread_self(), SCHED_RR, &sp);
    }
#endif
    volatile double x = 1.0001;
    while (g_run) {
        for (int i = 0; i < 10000; i++) x = sin(x) + 1.0001;
    }
    return NULL;
}

static int cmp_dbl(const void *a, const void *b) {
    double da = *(const double *)a, db = *(const double *)b;
    return (da > db) - (da < db);
}

static void ts_add_ns(struct timespec *t, long ns) {
    t->tv_nsec += ns;
    while (t->tv_nsec >= 1000000000L) { t->tv_nsec -= 1000000000L; t->tv_sec++; }
}

int main(int argc, char **argv) {
    int samples = (argc > 1) ? atoi(argv[1]) : 500;
    int hogs = (argc > 2) ? atoi(argv[2]) : 4;
    g_fifo = (argc > 3 && strcmp(argv[3], "fifo") == 0);
    const char *config = (argc > 4) ? argv[4] : "unnamed";
    const char *env = (argc > 5) ? argv[5] : "unspecified";
    if (hogs > 16) hogs = 16;

    int applied = 0;
    const char *sched_name = "default";
    if (g_fifo) {
        struct sched_param sp = {.sched_priority = 62};
        applied = (pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp) == 0);
        sched_name = "SCHED_FIFO_62";
    } else {
        applied = 1;
    }

    long tick_us = 0;
#ifdef __QNXNTO__
    struct _clockperiod cp = {.nsec = 100000, .fract = 0};
    if (ClockPeriod(CLOCK_REALTIME, &cp, NULL, 0) == 0) tick_us = 100;
    else tick_us = 1000;
#endif

    pthread_t th[16];
    for (int i = 0; i < hogs; i++) pthread_create(&th[i], NULL, cpu_hog, NULL);

    double *jitter = calloc((size_t)samples, sizeof(double));
    int misses_2ms = 0;
    struct timespec next;
    clock_gettime(CLOCK_MONOTONIC, &next);
    ts_add_ns(&next, 5 * PERIOD_NS);

    for (int i = 0; i < samples; i++) {
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL);
        struct timespec now;
        clock_gettime(CLOCK_MONOTONIC, &now);
        double late_us = ((double)(now.tv_sec - next.tv_sec) * 1e9 + (double)(now.tv_nsec - next.tv_nsec)) / 1000.0;
        if (late_us < 0.0) late_us = 0.0;
        jitter[i] = late_us;
        if (late_us > 2000.0) misses_2ms++;
        ts_add_ns(&next, PERIOD_NS);
    }

    g_run = 0;
    for (int i = 0; i < hogs; i++) pthread_join(th[i], NULL);

    qsort(jitter, (size_t)samples, sizeof(double), cmp_dbl);
    printf("{\"config\":\"%s\",\"os\":\"%s\",\"environment\":\"%s\",\"sched\":\"%s\",\"sched_applied\":%s,"
           "\"samples\":%d,\"cpu_hogs\":%d,\"timer_tick_us\":%ld,\"metric\":\"wake-up lateness vs absolute 1 ms schedule\","
           "\"p50_jitter_us\":%.2f,\"p99_jitter_us\":%.2f,\"max_jitter_us\":%.2f,\"deadline_misses_2ms\":%d}\n",
           config, OS_NAME, env, sched_name, applied ? "true" : "false", samples, hogs, tick_us,
           jitter[samples / 2], jitter[(int)(samples * 0.99)], jitter[samples - 1], misses_2ms);
    free(jitter);
    return 0;
}
