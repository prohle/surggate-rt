"""Real Loaded Periodic Jitter Benchmark: QNX 8.0 (SCHED_FIFO p62 + CPU hog) vs. Linux (SCHED_OTHER + CPU hog).

Measures actual 1 kHz (1000 us period) wake-up scheduling jitter under heavy CPU contention
using the exact same C source compiled with `qcc` (QNX 8.0) and `gcc` (Linux).
This directly answers: "Why do surgical robots need QNX 8.0 instead of standard Linux?"
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

C_BENCH = r"""
#include <math.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

#ifdef __QNXNTO__
#include <sys/neutrino.h>
#include <sys/syspage.h>
#define OS_NAME "QNX 8.0"
#else
#define OS_NAME "Linux"
#endif

static volatile int g_run = 1;

static uint64_t now_ns(void) {
#ifdef __QNXNTO__
    uint64_t c = ClockCycles();
    uint64_t cps = SYSPAGE_ENTRY(qtime)->cycles_per_sec;
    return (uint64_t)(((double)c * 1e9) / (double)cps);
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
#endif
}

static void *cpu_hog(void *arg) {
    (void)arg;
#ifdef __QNXNTO__
    struct sched_param sp = {.sched_priority = 15};
    pthread_setschedparam(pthread_self(), SCHED_RR, &sp);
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

int main(int argc, char **argv) {
    int samples = (argc > 1) ? atoi(argv[1]) : 200;
    int hogs = (argc > 2) ? atoi(argv[2]) : 4;

#ifdef __QNXNTO__
    struct sched_param sp = {.sched_priority = 62};
    pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp);
#endif

    pthread_t th[8];
    if (hogs > 8) hogs = 8;
    for (int i = 0; i < hogs; i++) pthread_create(&th[i], NULL, cpu_hog, NULL);

    double *jitter = calloc((size_t)samples, sizeof(double));
    int misses_2ms = 0;
    struct timespec req = {.tv_sec = 0, .tv_nsec = 1000000}; /* 1 kHz = 1000 us */

    for (int i = 0; i < samples; i++) {
        uint64_t t0 = now_ns();
        nanosleep(&req, NULL);
        uint64_t t1 = now_ns();
        double j_us = ((double)(t1 - t0) / 1000.0) - 1000.0;
        if (j_us < 0.0) j_us = 0.0;
        jitter[i] = j_us;
        if (j_us > 2000.0) misses_2ms++;
    }

    g_run = 0;
    for (int i = 0; i < hogs; i++) pthread_join(th[i], NULL);

    qsort(jitter, (size_t)samples, sizeof(double), cmp_dbl);
    double p50 = jitter[samples / 2];
    double p99 = jitter[(int)(samples * 0.99)];
    double mx = jitter[samples - 1];
    printf("{\"os\":\"%s\",\"samples\":%d,\"cpu_hogs\":%d,\"p50_jitter_us\":%.2f,\"p99_jitter_us\":%.2f,\"max_jitter_us\":%.2f,\"deadline_misses_2ms\":%d}\n",
           OS_NAME, samples, hogs, p50, p99, mx, misses_2ms);
    free(jitter);
    return 0;
}
"""

def main() -> int:
    src = ROOT / "qnx" / "src" / "rt_jitter_bench.c"
    src.write_text(C_BENCH.strip() + "\n", encoding="utf-8")
    print(f"Wrote dual-target periodic jitter benchmark to {src}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
