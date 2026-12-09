#!/usr/bin/env bash
# Linux half of the loaded periodic-jitter benchmark: 5 runs x 500 samples x 8 CPU hogs per configuration.
# linux_sched_fifo_wsl attempts SCHED_FIFO 62; without privilege the binary records sched_applied=false
# (this script never escalates privileges). Run it with sufficient privilege to obtain an equivalent
# real-time-class Linux result.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=benchmarks/results
mkdir -p "$OUT"
rm -f "$OUT"/linux_*.json
ENV="WSL2 Ubuntu 24.04 native, $(nproc) logical CPUs"
for i in 1 2 3 4 5; do
  ./qnx/build/linux/rt_jitter_bench_linux 500 8 default linux_default_wsl "$ENV" > "$OUT/linux_default_wsl_run$i.json"
done
for i in 1 2 3 4 5; do
  ./qnx/build/linux/rt_jitter_bench_linux 500 8 fifo linux_sched_fifo_wsl "$ENV" > "$OUT/linux_sched_fifo_wsl_run$i.json"
done
ls "$OUT"
