#!/bin/bash
set -eo pipefail

# Keep the existing x86 default. ARM64 boards have no standard port mapping.
iface=${1-can0}
if [[ $# == 0 && $(uname -m) =~ ^(aarch64|arm64)$ ]]; then
    if [[ ! -t 0 ]]; then
        echo 'Usage: bash scripts/set_can_interface.sh INTERFACE' >&2
        exit 2
    fi
    ip -br link show type can
    read -r -p 'CAN interface name: ' iface
fi
if (( $# > 1 )) || ! [[ "$iface" =~ ^[[:alnum:]_][[:alnum:]_.-]{0,14}$ ]]; then
    echo 'Usage: bash scripts/set_can_interface.sh INTERFACE' >&2
    exit 2
fi
# Verify the kernel link kind before any privileged operation. This also
# excludes vcan/vxcan devices, which do not have a configurable bitrate.
if ! ip -o link show dev "$iface" type can | grep -Eq '(^|[[:space:]])link/can([[:space:]]|$)'; then
    echo "No CAN interface named $iface. Check: ip -br link show type can" >&2
    exit 2
fi

sudo ip link set dev "$iface" down
sudo ip link set dev "$iface" txqueuelen 10000
sudo ip link set dev "$iface" type can bitrate 1000000
sudo ip link set dev "$iface" up
sleep 0.5
ip link show dev "$iface"

echo 'CAN interface Set DONE.'
