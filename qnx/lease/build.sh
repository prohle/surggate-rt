#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source "${QNX_SDP_ENV:-$HOME/qnx800/qnxsdp-env.sh}"
out=${1:-qnx/build/lease}
mkdir -p "$out"
python3 qnx/lease/fixture.py "$out"
qcc -Vgcc_nto${ARCH:-x86_64} -O2 -Wall -Wextra -Werror -I"$out" -o "$out/sg" qnx/lease/{controller,supervisor}.c -lsocket -lm
sha256sum qnx/lease/*.{c,h,sh,py} qnx/src/surggate_rt.c cardiac/naghavi.csv evidence/timeline/FREEZE.jsonl > "$out/sources.txt"
(cd "$out" && sha256sum sg data.h cases.txt > inputs.txt)
