#!/usr/bin/env bash
# Start the documented ROS 2 driver on virtual CAN. Run as root in a throwaway ROS container
# (docker run --privileged) after loading can_raw and vxcan on the host.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
export ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=174 LIBGL_ALWAYS_SOFTWARE=1
apt-get update
apt-get install -y iproute2 procps xvfb xauth
ip link add can0 type vxcan peer name peer0  # fails instead of touching an existing can0
ip link set can0 up
ip link set peer0 up
bash "scripts/setup_ros_$ROS_DISTRO.sh"
source scripts/ros_env.sh
xvfb-run -a python3 scripts/ci/check_ros_bringup.py
