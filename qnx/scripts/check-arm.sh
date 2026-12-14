#!/usr/bin/env bash
# Source qnxsdp-env.sh first. No board or guest is started.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
: "${QNX_TARGET:?Source the QNX SDP 8.0 environment first}"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
echo "QNX SDP 8.0 | qcc -Vgcc_ntoaarch64le | compile and ELF checks only"
sha256sum Makefile src/*.c cycle.patch capsule.patch
for variant in baseline cycle capsule; do
    dir=$work/$variant
    mkdir -p "$dir/src"
    cp src/*.c "$dir/src/"
    if [[ $variant != baseline ]]; then
        patch --batch --fuzz=0 -s -p0 -d "$dir/src" < "$variant.patch"
    fi
    make -s --no-print-directory -C "$dir" -f "$PWD/Makefile" ARCH=aarch64le QCC=qcc qnx
    echo "$variant"
    for program in surggate_rt surggate_supervisor rt_jitter_bench; do
        elf=$dir/build/qnx_aarch64le/$program
        readelf -W -h -l -d "$elf" > "$work/header"
        grep -Eq 'Machine: +AArch64$' "$work/header"
        grep -Fq 'Requesting program interpreter: /usr/lib/ldqnx-64.so.2]' "$work/header"
        printf '  %s | AArch64 | /usr/lib/ldqnx-64.so.2 | ' "$program"
        awk '/\(NEEDED\)/ {print $NF}' "$work/header" | paste -sd ' ' -
    done
done
