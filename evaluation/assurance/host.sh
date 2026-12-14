#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 qnx/lease/fixture.py "$tmp"
gcc -std=gnu11 -Wall -Wextra -Werror -O1 -g -fno-omit-frame-pointer \
    -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie \
    -I"$tmp" -Iqnx/lease -Iqnx/live evaluation/assurance/authority_test.c \
    -pthread -lm -o "$tmp/authority"
"$tmp/authority"
