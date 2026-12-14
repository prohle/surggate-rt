#!/usr/bin/env bash
# Ubuntu-24.04 host. Use a fresh disposable guest, without Studio or other clients.
set -eo pipefail
cd "$(dirname "$0")/../.."
source "${QNX_SDP_ENV:-$HOME/qnx800/qnxsdp-env.sh}"
set -u
if [[ ${QNX_LIVE:-0} == 1 ]]; then
    if [[ -n ${QNX_SOAK:-} || ${QNX_LEASE:-0}${QNX_CAPTURE:-0}${QNX_TIMELINE:-0}${QNX_SWEEP:-0}${QNX_TRACE:-0} != 00000 ]]; then
        echo "Use archived experiments separately from live Studio" >&2
        exit 2
    fi
    export QNX_STUDIO=1
fi
if [[ ${QNX_SWEEP:-0} == 1 ]]; then
    if [[ ${QNX_CAPTURE:-0} == 1 || ${QNX_TIMELINE:-0} == 1 || ${QNX_CAPSULE:-0} == "${QNX_CYCLE:-0}" ]]; then
        echo "Select only QNX_CYCLE=1 or QNX_CAPSULE=1 with QNX_SWEEP=1" >&2
        exit 2
    fi
    export QNX_CAPTURE=1
fi
if [[ ${QNX_CAPSULE:-0} == 1 ]]; then
    if [[ ${QNX_CAPTURE:-0} != 1 || ${QNX_CYCLE:-0} == 1 || ${QNX_TIMELINE:-0} == 1 ]]; then
        echo "Use QNX_CAPSULE=1 with QNX_CAPTURE=1 or QNX_SWEEP=1" >&2
        exit 2
    fi
fi
if [[ ${QNX_CYCLE:-0} == 1 && ${QNX_TIMELINE:-0} != 1 && ${QNX_CAPTURE:-0} != 1 ]]; then
    echo "Use QNX_CYCLE=1 with QNX_CAPTURE=1 or QNX_TIMELINE=1" >&2
    exit 2
fi
out=$(mktemp -d evidence/target-XXXXXXXX)
echo "Evidence directory $out"
git rev-parse HEAD > "$out/revision.txt" 2>/dev/null || echo "source archive" > "$out/revision.txt"
git status --porcelain --untracked-files=no >> "$out/revision.txt" 2>/dev/null || true
if [[ ${QNX_CAPSULE:-0} == 1 || ${QNX_TIMELINE:-0} == 1 || ${QNX_CYCLE:-0} == 1 || ${QNX_STUDIO:-0} == 1 ]]; then
    # Instrument copies only. Never mix probe and baseline binaries.
    mkdir "$out/src"
    cp qnx/src/*.c "$out/src/"
    patches=()
    if [[ ${QNX_CAPSULE:-0} == 1 ]]; then patches+=(qnx/capsule.patch); fi
    if [[ ${QNX_CYCLE:-0} == 1 ]]; then patches+=(qnx/cycle.patch); fi
    if [[ ${QNX_TIMELINE:-0} == 1 ]]; then patches+=(qnx/timeline.patch); fi
    if [[ ${QNX_STUDIO:-0} == 1 ]]; then patches+=(qnx/studio-v2.patch); fi
    if [[ ${QNX_LIVE:-0} == 1 ]]; then patches+=(qnx/live/studio.patch); fi
    for change in "${patches[@]}"; do
        patch --batch --fuzz=0 -d "$out/src" -p0 < "$change"
    done
    if [[ ${QNX_LIVE:-0} == 1 ]]; then
        cp qnx/live/*.h qnx/lease/geometry.h "$out/src/"
        python3 qnx/lease/fixture.py "$out/src"
        patches+=(qnx/live/*.h qnx/lease/{geometry.h,fixture.py} evaluation/live_{peer,studio}.py evaluation/{check_live,leases,certify_commands}.py qnx/scripts/{run-target,verify}.sh studio/{server.py,lab.html} cardiac/{replay,mcsharry_igtl,ai_tavr_planner}.py)
    fi
    if [[ ${QNX_STUDIO:-0} == 1 ]]; then
        python3 qnx/scripts/studio_policy.py "$out/src/surggate_rt.c"
        patches+=(qnx/scripts/studio_policy.py)
    fi
    make --no-print-directory -C "$out" -f "$PWD/qnx/Makefile" qnx 2>&1 | tee "$out/build.txt"
    bin=$out/build/qnx_x86_64
    (cd "$out" && sha256sum src/*.c build/qnx_x86_64/surggate_{rt,supervisor}) > "$out/instrumented.txt"
    sha256sum qnx/src/*.c "${patches[@]}" evaluation/timeline_trial.py cardiac/naghavi.csv > "$out/sha256.txt"
else
    make --no-print-directory -C qnx qnx 2>&1 | tee "$out/build.txt"
    bin=qnx/build/qnx_x86_64
    sha256sum "$bin"/surggate_{rt,supervisor} qnx/src/*.c cardiac/naghavi.csv cardiac/*.py tests/*.py evaluation/verify_replay.py > "$out/sha256.txt"
fi
guest="${QNX_GUEST:-root@127.0.0.1}"
port="${QNX_SSH_PORT:-2222}"
# Pin the matching mkqnximage public key when available. Never disable host checking.
tmp=$(mktemp -d)
img=${QNX_IMAGE:-$HOME/qnx800-vm/output/disk-qemu}
pub=${QNX_HOST_PUBKEY:-$(dirname "$img")/../local/misc_files/ssh_host_ed25519_key.pub}
opts=()
if [[ "$guest" == root@127.0.0.1 && -r "$pub" ]]; then
    awk -v port="$port" '{print "[127.0.0.1]:" port,$1,$2}' "$pub" > "$tmp/hosts"
    opts=(-o "UserKnownHostsFile=$tmp/hosts" -o StrictHostKeyChecking=yes)
fi
opts+=(-o ControlMaster=auto -o "ControlPath=$tmp/link" -o ControlPersist=30s)
cleanup_ssh() {
    ssh -O exit -S "$tmp/link" -p "$port" "$guest" 2>/dev/null || true
    rm -f "$tmp/hosts"
    rmdir "$tmp" 2>/dev/null || true
}
trap cleanup_ssh EXIT
remote() { ssh "${opts[@]}" -p "$port" "$guest" "$@"; }
remote uname -a | tee "$out/uname.txt"
grep -Eq '^QNX .* 8\.0' "$out/uname.txt"
remote 'test ! -e /dev/surggate/arm && test ! -e /dev/surggate/actuator'
dir=/tmp/sg-$(basename "$out")
remote "mkdir $dir"
if [[ ${QNX_LEASE:-0} == 1 ]]; then
    bash qnx/lease/build.sh "$out"
    scp "${opts[@]}" -O -P "$port" "$out"/{sg,cases.txt} qnx/lease/guest.sh "$guest:$dir/"
    remote "chmod 755 $dir/sg && sh $dir/guest.sh $dir" >"$out/events.txt" 2>"$out/guest.err"
    grep -E '^(CONFIG|RESULT)' "$out/events.txt"
    python3 evaluation/leases.py --run "$out" >"$out/report.json"
    echo "Independently checked report in $out/report.json"
    exit 0
fi
scp "${opts[@]}" -O -P "$port" "$bin"/surggate_{rt,supervisor} "$guest:$dir/"
remote "chmod 755 $dir/surggate_*; $dir/surggate_supervisor $dir/surggate_rt 18944 18950 </dev/null >$dir/session.log 2>&1 &"
sleep 2
remote "cat /dev/surggate/arm; cat /dev/surggate/actuator; pidin -F '%a %b %p %J %N' | grep -E 'surggate_rt|urggate_supervisor'" | tee "$out/guest.txt"
grep -Eq '62f .*surggate_rt' "$out/guest.txt"
grep -Eq '63f .*urggate_supervisor' "$out/guest.txt"
if [[ ${QNX_STUDIO:-0} == 1 ]]; then
    # A non-controller process must not write the simulated resource manager.
    if remote "echo 'ESTOP UNAUTHORIZED' >/dev/surggate/actuator" 2>"$out/authorization.err"; then
        echo "Unauthorized writer accepted" >&2
        exit 1
    fi
    remote "cat /dev/surggate/actuator" >"$out/authorization.json"
    if grep -q UNAUTHORIZED "$out/authorization.json"; then exit 1; fi
fi
if [[ ${QNX_LIVE:-0} == 1 ]]; then
    result=0
    python3 evaluation/live_peer.py >"$out/peer.jsonl" 2>"$out/peer.err" || result=$?
    if (( result == 0 )); then
        python3 evaluation/live_studio.py >"$out/studio.jsonl" 2>>"$out/peer.err" || result=$?
    fi
    remote "cat $dir/session.log" >"$out/session.log"
    if (( result == 0 )); then
        python3 evaluation/check_live.py "$out" >"$out/live-report.json" 2>>"$out/peer.err" || result=$?
    fi
    cat "$out/peer.err"
    exit "$result"
fi
if [[ -n ${QNX_SOAK:-} ]]; then
    [[ ${QNX_STUDIO:-0} == 1 ]] || { echo "Use QNX_STUDIO=1 for soak"; exit 1; }
    sha256sum evaluation/soak.py tests/watchdog.py >> "$out/sha256.txt"
    result=0
    python3 evaluation/soak.py "$QNX_SOAK" > "$out/soak.jsonl" 2> "$out/soak.err" || result=$?
    remote "cat $dir/session.log" > "$out/session.log"
    tail -1 "$out/soak.jsonl"
    cat "$out/soak.err" >&2
    exit "$result"
fi
if [[ ${QNX_TIMELINE:-0} == 1 ]]; then
    failed=0
    for mode in STALL FREEZE; do
        remote "tracelogger -s 3 -f $dir/$mode.kev" &
        tracer=$!
        sleep .6
        python3 evaluation/timeline_trial.py "$mode" > "$out/$mode.jsonl" 2> "$out/$mode.err" || failed=1
        wait "$tracer"
        remote "cat $dir/session.log" > "$out/session.log"
        scp "${opts[@]}" -O -P "$port" "$guest:$dir/$mode.kev" "$out/"
        traceprinter -f "$out/$mode.kev" | grep -E 'SG_(PROBE|ACCEPT|STALL|STOP)|SURGGATE_WD_TRIP|EVT FAULT_INJECT' | cut -d '"' -f2 > "$out/$mode.txt"
        tail -1 "$out/$mode.jsonl" | cut -c1-170
    done
    if (( failed )); then echo "Interrupted trial retained in $out" >&2; exit 1; fi
    python3 evaluation/check_timeline.py "$out" | tee "$out/timeline.json"
    exit 0
fi
if [[ ${QNX_SWEEP:-0} == 1 ]]; then
    sha256sum evaluation/pose_sweep.py cardiac/replay.py cardiac/mcsharry_igtl.py >> "$out/sha256.txt"
    if ! python3 evaluation/pose_sweep.py --record "$out"; then
        remote "cat /dev/surggate/arm; cat /dev/surggate/actuator; cat $dir/session.log" > "$out/interrupted.txt" || true
        echo "Sweep failed. Partial data retained in $out." >&2
        exit 1
    fi
    sleep 1
    remote "cat /dev/surggate/arm; cat /dev/surggate/actuator" > "$out/after.txt"
    exit 0
fi
if [[ ${QNX_CAPTURE:-0} == 1 ]]; then
    if ! python3 evaluation/capture_commands.py "$out" | tee "$out/requests.txt"; then
        remote "cat /dev/surggate/arm; cat /dev/surggate/actuator; cat $dir/session.log" > "$out/interrupted.txt" || true
        echo "Incomplete recording in $out. No certificate issued." >&2
        exit 1
    fi
    sleep 1
    remote "cat /dev/surggate/arm; cat /dev/surggate/actuator; cat $dir/session.log" > "$out/after.txt"
    if [[ ${QNX_CAPSULE:-0} == 1 || ${QNX_CYCLE:-0} == 1 ]]; then
        python3 evaluation/check_cycle.py "$out" | tee "$out/cycle.json"
    else
        python3 evaluation/certify_commands.py "$out" | tee "$out/certificate.json"
    fi
    echo "Command capture only. Evidence saved in $out"
    exit 0
fi
python3 -m unittest discover -s tests -v 2>&1 | tee "$out/tests.txt"
python3 tests/test_edge_cases.py 18944 18950 | tee "$out/edges.txt"
python3 tests/watchdog.py | tee "$out/trials.jsonl"
python3 evaluation/verify_replay.py 18944 "QNX 8.0" --no-prediction > "$out/control.json"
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
grep -q 'EVT LOOP_STALLED' "$out/after.txt"
if [[ ${QNX_TRACE:-0} == 1 ]]; then
    remote "tracelogger -s 2 -f $dir/trace.kev" &
    tracer=$!
    sleep .6
    PYTHONPATH=tests python3 -c 'from watchdog import trial; print(trial("FREEZE"))' > "$out/trace-trial.txt"
    wait "$tracer"
    scp "${opts[@]}" -O -P "$port" "$guest:$dir/trace.kev" "$out/"
    traceprinter -f "$out/trace.kev" | grep -E 'SURGGATE_|EVT (FAULT_INJECT|WATCHDOG_TIMEOUT|ACTUATOR_STATE|RESPAWN)' > "$out/trace.txt"
    grep -q SURGGATE_WD_TRIP "$out/trace.txt"
fi
echo "Completed. Evidence saved in $out"
