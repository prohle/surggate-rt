#!/usr/bin/env bash
# Standalone experiment. Do not change the pinned Studio or benchmark sources.
set -eo pipefail
cd "$(dirname "$0")/../.."
source "${QNX_SDP_ENV:-$HOME/qnx800/qnxsdp-env.sh}"
set -u
out=$(mktemp -d evidence/target-XXXXXXXX)
echo "Evidence directory $out"
git rev-parse HEAD >"$out/revision.txt"
git status --porcelain -uno >>"$out/revision.txt"
cp qnx/lease/{controller,supervisor}.c "$out/"
patch --batch --fuzz=0 -p0 -d "$out" <qnx/compare/rules.patch
python3 qnx/lease/fixture.py "$out"
cp qnx/compare/plan.txt "$out/cases.txt"
qcc -Vgcc_ntox86_64 -O2 -Wall -Wextra -Werror -Iqnx/lease -Iqnx/src -I"$out" \
    -o "$out/sg" "$out"/{controller,supervisor}.c -lsocket -lm
sha256sum qnx/compare/{plan.txt,rules.patch,run.sh} qnx/lease/{controller.c,supervisor.c,geometry.h,runtime.h,fixture.py,guest.sh} qnx/src/surggate_rt.c cardiac/naghavi.csv evidence/timeline/FREEZE.jsonl >"$out/sources.txt"
(cd "$out" && sha256sum sg data.h cases.txt controller.c supervisor.c >inputs.txt)
img=${QNX_IMAGE:-$HOME/qnx800-vm/output/disk-qemu}
pub=${QNX_HOST_PUBKEY:-$(dirname "$img")/../local/misc_files/ssh_host_ed25519_key.pub}
key=$(mktemp)
trap 'rm -f "$key"' EXIT
awk '{print "[127.0.0.1]:2222",$1,$2}' "$pub" >"$key"
opts=(-o BatchMode=yes -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$key")
guest=root@127.0.0.1
bash qnx/scripts/qemu_run.sh "$img" -snapshot -monitor none </dev/null >"$out/console" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true; rm -f "$key"' EXIT
for i in {1..90}; do
    kill -0 "$pid"
    if ssh -o ConnectTimeout=2 "${opts[@]}" -p 2222 "$guest" uname -a >"$out/uname.txt" 2>"$out/ssh.err"; then break; fi
    sleep 1
done
kill -0 "$pid"
grep -E '^QNX .* 8\.0' "$out/uname.txt"
dir=/tmp/sg-$(basename "$out")
ssh "${opts[@]}" -p 2222 "$guest" "mkdir $dir"
scp -O "${opts[@]}" -P 2222 "$out"/{sg,cases.txt} qnx/lease/guest.sh "$guest:$dir/"
ssh "${opts[@]}" -p 2222 "$guest" "chmod 755 $dir/sg && sh $dir/guest.sh $dir" >"$out/events.txt" 2>"$out/guest.err"
grep -E '^(CONFIG|STOP|RESULT)' "$out/events.txt"
test "$(grep -c '^RESULT 0$' "$out/events.txt")" = 9
