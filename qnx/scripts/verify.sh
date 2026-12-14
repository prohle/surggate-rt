#!/usr/bin/env bash
# Ubuntu-24.04 host. Use a fresh disposable guest, without Studio or other clients.
set -eo pipefail
cd "$(dirname "$0")/../.."
source "${QNX_SDP_ENV:-$HOME/qnx800/qnxsdp-env.sh}"
set -u
out=$(mktemp -d evidence/target-XXXXXXXX)
echo "Evidence directory $out"
git rev-parse HEAD > "$out/revision.txt" 2>/dev/null || echo "source archive" > "$out/revision.txt"
git status --porcelain --untracked-files=no >> "$out/revision.txt" 2>/dev/null || true
make -C qnx qnx 2>&1 | tee "$out/build.txt"
bin=qnx/build/qnx_x86_64
sha256sum "$bin"/surggate_{rt,supervisor} qnx/src/*.c cardiac/naghavi.csv > "$out/sha256.txt"
guest="${QNX_GUEST:-root@127.0.0.1}"
port="${QNX_SSH_PORT:-2222}"
remote() { ssh -p "$port" "$guest" "$@"; }
remote uname -a | tee "$out/uname.txt"
grep -Eq '^QNX .* 8\.0' "$out/uname.txt"
remote 'test ! -e /dev/surggate/arm && test ! -e /dev/surggate/actuator'
dir=/tmp/sg-$(basename "$out")
remote "mkdir $dir"
scp -O -P "$port" "$bin"/surggate_{rt,supervisor} "$guest:$dir/"
remote "chmod 755 $dir/surggate_*; $dir/surggate_supervisor $dir/surggate_rt 18944 18950 </dev/null >$dir/session.log 2>&1 &"
sleep 2
remote "cat /dev/surggate/arm; cat /dev/surggate/actuator; pidin -p surggate_rt threads" | tee "$out/guest.txt"
python3 -m unittest discover -s tests -v 2>&1 | tee "$out/tests.txt"
python3 tests/test_edge_cases.py 18944 18950 | tee "$out/edges.txt"
python3 evaluation/verify_replay.py 18944 "QNX 8.0" > "$out/replay.json"
sleep 1
remote "cat /dev/surggate/arm; cat /dev/surggate/actuator; cat $dir/session.log" > "$out/after.txt"
python3 - "$out" <<'PY'
import json, sys
from pathlib import Path
out = Path(sys.argv[1])
arm, actuator = map(json.loads, (out / "after.txt").read_text().splitlines()[:2])
report = json.loads((out / "replay.json").read_text())
if not (arm.get("predictor") == "cycle_template_v2" and arm["frames"] >= 6000
        and arm["actuator"] == actuator["state"] == "ESTOP"
        and actuator["reason"] == "INPUT_TIMEOUT" and actuator["watchdog_trips"] > 0
        and actuator["hb_pulses"] > 0 and report["endpoint_os"] == "QNX 8.0"):
    sys.exit("Target identity, replay, watchdog or timeout check failed")
print("Verified QNX 8.0, watchdog recovery and input timeout")
PY
echo "Completed. Evidence saved in $out"
