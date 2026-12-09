#!/usr/bin/env bash
# Build SurgGate-RT for QNX 8.0 (qcc, needs the SDP environment) and Linux (gcc) from the same sources.
set -euo pipefail
cd "$(dirname "$0")"
SDP="${QNX_SDP_ENV:-$HOME/qnx800/qnxsdp-env.sh}"
mkdir -p build/qnx_x86_64 build/linux
if [ -f "$SDP" ]; then
  # shellcheck disable=SC1090
  source "$SDP" >/dev/null
  for s in surggate_rt surggate_supervisor; do
    qcc -Vgcc_ntox86_64 -O2 -Wall -Wextra -o "build/qnx_x86_64/$s" "src/$s.c" -Vgcc_ntox86_64 -lsocket -lm
  done
  qcc -Vgcc_ntox86_64 -O2 -Wall -Wextra -o build/qnx_x86_64/rt_jitter_bench src/rt_jitter_bench.c -Vgcc_ntox86_64 -lm
else
  echo "QNX SDP env not found; skipping qcc builds"
fi
gcc -O2 -Wall -Wextra -o build/linux/surggate_rt_linux src/surggate_rt.c -lpthread -lm
gcc -O2 -Wall -Wextra -o build/linux/surggate_supervisor_linux src/surggate_supervisor.c -lpthread
gcc -O2 -Wall -Wextra -o build/linux/rt_jitter_bench_linux src/rt_jitter_bench.c -lpthread -lm
echo BUILD_OK
