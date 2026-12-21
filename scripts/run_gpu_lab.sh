#!/bin/sh
set -eu

if [ "$#" -ne 2 ] || ! printf '%s' "$1" | grep -Eq '^[0-9a-f]{32}$' ||
    [ "${#1}" -ne 32 ] || { [ "$2" != 0 ] && [ "$2" != 1 ]; }; then
    echo 'Usage: run_gpu_lab.sh RUN_HEX_32 HALF_0_OR_1' >&2
    exit 2
fi

exec systemd-run --quiet --collect --wait --pipe --unit=ocn-gpu-lab \
    -p DynamicUser=yes -p PrivateNetwork=yes -p RestrictAddressFamilies=AF_UNIX \
    -p IPAddressDeny=any -p NoNewPrivileges=yes -p CapabilityBoundingSet= \
    -p ProtectSystem=strict -p ProtectHome=yes -p PrivateTmp=yes \
    -p ProtectKernelTunables=yes -p ProtectKernelModules=yes -p ProtectControlGroups=yes \
    -p DevicePolicy=closed -p 'DeviceAllow=/dev/nvidia0 rw' \
    -p 'DeviceAllow=/dev/nvidiactl rw' -p 'DeviceAllow=/dev/nvidia-uvm rw' \
    -p MemoryMax=2G -p TasksMax=64 -p CPUQuota=100% -p RuntimeMaxSec=30s \
    /usr/bin/python3 -I -B /opt/ocn/scripts/gpu_lab.py --worker "$2" --run "$1"
