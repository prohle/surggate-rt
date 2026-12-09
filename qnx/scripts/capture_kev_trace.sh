#!/usr/bin/env bash
# Reproduce evidence/surggate.kev and evidence/qnx_kernel_trace_excerpt.txt
# Part 1 (inside the QNX 8.0 QEMU guest while traffic + FREEZE + KILL faults run):
#   /system/bin/tracelogger -s 5 -f /tmp/surggate.kev
#   { uname -a; cat /dev/surggate/arm; cat /dev/surggate/actuator; pidin -F '%a %b %p %J %N' | grep -E 'pid|surggate'; } > /tmp/qnx_guest_inspect.txt
#   /system/bin/curl -s -X POST --data-binary @/tmp/surggate.kev http://10.0.2.2:19100/surggate.kev
#   /system/bin/curl -s -X POST --data-binary @/tmp/qnx_guest_inspect.txt http://10.0.2.2:19100/qnx_guest_inspect.txt
#
# Part 2 (on the Linux/WSL host with QNX SDP 8.0 installed):
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SDP="${QNX_SDP_ENV:-$HOME/qnx800/qnxsdp-env.sh}"
# shellcheck disable=SC1090
source "$SDP" >/dev/null
KEV="$ROOT/evidence/surggate.kev"
OUT="$ROOT/evidence/qnx_kernel_trace_excerpt.txt"
{
  (traceprinter -f "$KEV" | head -n 36) || true
  echo ""
  echo "--- FILTERED SURGGATE USREVENT, PULSE & RESOURCE-MANAGER KERNEL EVENTS ---"
  (traceprinter -f "$KEV" | grep -B 1 -A 1 -E 'USREVENT|/dev/surggate/|tmp/surggate' | head -n 110) || true
} > "$OUT"
echo "Decoded $KEV -> $OUT"
