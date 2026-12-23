#!/usr/bin/env bash
# Source this file; never starts a node, modifies CAN or enables a motor.
if [ -z "${BASH_VERSION:-}" ]; then
  echo 'Open Bash first, then use: source scripts/ros_env.sh' >&2
  return 2 2>/dev/null || exit 2
fi
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  echo 'Use: source scripts/ros_env.sh' >&2
  exit 2
fi
_milly_ros_environment() {
  local root distro python_minor underlay overlay status=0 restore_nounset=false
  if [[ "${1:-}" == --* ]]; then
    echo 'Use: source scripts/ros_env.sh' >&2
    return 2
  fi
  root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)" || return
  case "$(if [[ -f /etc/os-release ]]; then . /etc/os-release; echo "${ID:-}:${VERSION_ID:-}"; fi)" in
    ubuntu:22.04) distro=humble; python_minor=10 ;;
    ubuntu:24.04) distro=jazzy; python_minor=12 ;;
    *) echo 'Requires Ubuntu 22.04 (Humble) or Ubuntu 24.04 (Jazzy).' >&2; return 1 ;;
  esac
  case "$distro:$(uname -m)" in
    humble:aarch64|humble:arm64|humble:x86_64|jazzy:x86_64) ;;
    humble:*) echo 'ROS 2 Humble on Ubuntu 22.04 requires x86_64 or ARM64.' >&2; return 1 ;;
    jazzy:*) echo 'ROS 2 Jazzy on Ubuntu 24.04 requires x86_64.' >&2; return 1 ;;
  esac
  underlay="/opt/ros/$distro/setup.bash"
  [[ -z "${ROS_DISTRO:-}" || "$ROS_DISTRO" == "$distro" ]] || { echo 'Open a fresh terminal without another ROS distribution loaded.' >&2; return 1; }
  [[ -f "$underlay" ]] || { echo "ROS 2 $distro is missing." >&2; return 1; }
  overlay="$root/install/ros-native/local_setup.bash"
  [[ -z "${CONDA_PREFIX:-}${VIRTUAL_ENV:-}" ]] || {
    echo 'Open a fresh Bash terminal without an active virtual environment or Conda.' >&2; return 1;
  }
  [[ -f "$overlay" ]] || { echo "Milly ROS build is missing. Run bash scripts/setup_ros_$distro.sh." >&2; return 1; }
  python3 -c 'import sys; assert sys.version_info[:2] == (3, int(sys.argv[1])) and sys.base_prefix == sys.prefix == "/usr", f"Use /usr/bin/python3 (Python 3.{sys.argv[1]}) in a fresh Bash terminal."' "$python_minor" || return
  unset PYTHONNOUSERSITE
  export MOTOMIND_CONFIG_DIR="$root/profiles"
  # ROS/colcon setup files read optional unset variables. Preserve the caller's
  # nounset option even when activation or either setup file fails.
  [[ $- == *u* ]] && restore_nounset=true
  set +u
  source "$underlay" && source "$overlay" || status=$?
  if "$restore_nounset"; then set -u; fi
  [[ $status -eq 0 ]] || return "$status"
  echo "Milly ROS 2 $distro environment ready (no node started)."
}
_milly_ros_environment "${1:-}"
