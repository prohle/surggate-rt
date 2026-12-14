#!/usr/bin/env bash
# Launch a disposable guest and stop only this QEMU instance on exit.
set -eo pipefail
cd "$(dirname "$0")/../.."
img="${QNX_IMAGE:-$HOME/qnx800-vm/output/disk-qemu}"
sdp="${QNX_SDP_ENV:-$HOME/qnx800/qnxsdp-env.sh}"
for f in "$img" "$sdp"; do
    if [[ ! -r "$f" ]]; then echo "Cannot read $f" >&2; exit 1; fi
done
for tool in make python3 qemu-system-x86_64 ssh scp sha256sum; do
    command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 1; }
done
(source "$sdp"; command -v qcc)
export QNX_GUEST=root@127.0.0.1 QNX_SSH_PORT=2222
export QNX_IMAGE="$img"
log=$(mktemp evidence/qemu-XXXXXXXX)
echo "QEMU console: $log"
bash qnx/scripts/qemu_run.sh "$img" -snapshot -monitor none </dev/null >"$log" 2>&1 &
pid=$!
cleanup() {
    if kill -0 "$pid" 2>/dev/null; then kill "$pid" || true; fi
    wait "$pid" || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM
python3 - "$pid" "$log" <<'PY'
import os, socket, sys, time
pid, log = int(sys.argv[1]), sys.argv[2]
until = time.monotonic() + 120
while time.monotonic() < until:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        sys.exit(f"QEMU exited. Check {log} and ports 2222, 18944, 18950.")
    try:
        with socket.create_connection(("127.0.0.1", 2222), timeout=2) as conn:
            if conn.recv(255).startswith(b"SSH-"):
                break
    except OSError:
        pass
    time.sleep(1)
else:
    sys.exit(f"No guest SSH banner after 120 s. Check {log} and guest sshd.")
PY
kill -0 "$pid"
case "${1:-}" in
    --studio) export QNX_STUDIO=1 QNX_LIVE=1 ;;
    --archive-studio) export QNX_STUDIO=1 QNX_LIVE=0 ;;
esac
bash qnx/scripts/verify.sh
if [[ "${1:-}" == --studio || "${1:-}" == --archive-studio ]]; then python3 studio/server.py; fi
echo "Target verification passed. Closing disposable guest."
