#!/usr/bin/env bash
# Boot the QNX 8.0 x86_64 image (built with mkqnximage) in QEMU with the ports SurgGate-RT needs:
#   18944 controller (OpenIGTLink-style frames)   18950 supervisor control/status   2222 ssh
# usage: qnx/scripts/qemu_run.sh [/path/to/disk-qemu]
set -euo pipefail
IMG="${1:-$HOME/qnx800-vm/output/disk-qemu}"
exec qemu-system-x86_64 \
  -m 1024 -smp 2 -cpu "${QNX_CPU:-max,-sha-ni,-avx2,-aes}" \
  -drive file="$IMG",format=raw,if=ide \
  -netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22,hostfwd=tcp:127.0.0.1:18944-:18944,hostfwd=tcp:127.0.0.1:18950-:18950 \
  -device virtio-net-pci,netdev=net0 \
  -nographic "${@:2}"
