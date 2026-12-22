#!/usr/bin/env bash
# Install SDK wheels, build ROS sources and run import/model checks. Never opens CAN.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DISTRO="${1:-}"
case "$DISTRO" in
  humble) UBUNTU_VERSION=22.04; PYTHON_MINOR=10; ARCHITECTURES='x86_64 or ARM64' ;;
  jazzy) UBUNTU_VERSION=24.04; PYTHON_MINOR=12; ARCHITECTURES=x86_64 ;;
  *) echo 'Use scripts/setup_ros_humble.sh or scripts/setup_ros_jazzy.sh.' >&2; exit 2 ;;
esac
shift
DRY_RUN=false
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=true ;;
    --help)
      echo "Usage: bash scripts/setup_ros_$DISTRO.sh [--dry-run]"
      echo "Requires Ubuntu $UBUNTU_VERSION ($ARCHITECTURES) and an installed ROS 2 $DISTRO environment."
      echo 'Installs Python wheels to the system Python user site.'
      exit 0 ;;
    *) echo 'Unknown argument. Use --help.' >&2; exit 2 ;;
  esac
done
MACHINE="$(uname -m)"
case "$DISTRO:$MACHINE" in
  humble:aarch64|humble:arm64|humble:x86_64|jazzy:x86_64) ;;
  *) echo "ROS 2 $DISTRO on Ubuntu $UBUNTU_VERSION requires $ARCHITECTURES." >&2; exit 1 ;;
esac
[[ -f /etc/os-release && "$(. /etc/os-release; echo "${ID:-}:${VERSION_ID:-}")" == "ubuntu:$UBUNTU_VERSION" ]] || {
  echo "Requires Ubuntu $UBUNTU_VERSION." >&2; exit 1;
}
UNDERLAY="/opt/ros/$DISTRO/setup.bash"
[[ -f "$UNDERLAY" ]] || {
  echo "Install ROS 2 $DISTRO on Ubuntu $UBUNTU_VERSION first (see docs/SDK_ROS2_guide.md)." >&2; exit 1;
}
[[ -z "${ROS_DISTRO:-}" || "$ROS_DISTRO" == "$DISTRO" ]] || {
  echo 'Open a fresh terminal without another ROS distribution loaded.' >&2; exit 1;
}
[[ -z "${VIRTUAL_ENV:-}${CONDA_PREFIX:-}" ]] || {
  echo 'Open a fresh Bash terminal without an active virtual environment or Conda.' >&2; exit 1;
}
PYTHON=/usr/bin/python3
"$PYTHON" -c 'import sys; assert sys.version_info[:2] == (3, int(sys.argv[1])) and sys.prefix == sys.base_prefix == "/usr", f"Requires system Python 3.{sys.argv[1]}"' "$PYTHON_MINOR"
[[ -f "$ROOT/ros/src/milly_sdk_ros/package.xml" ]] || { echo 'ROS sources missing; use the complete release bundle.' >&2; exit 1; }
BUILD_BASE=build/ros-native
INSTALL_BASE=install/ros-native
PIP_ENV=(env)
unset PYTHONNOUSERSITE
if [[ "$DISTRO" == jazzy ]]; then
  PIP_ENV+=(PIP_BREAK_SYSTEM_PACKAGES=1)
fi
run() {
  if "$DRY_RUN"; then printf '[dry-run]'; printf ' %q' "$@"; printf '\n'; else "$@"; fi
}
APT_PACKAGES=(
  build-essential cmake python3-pip python3-yaml python3-tk python3-cairo python3-cffi
  python3-colcon-common-extensions libusb-1.0-0 libgomp1
  "ros-$DISTRO-rosidl-default-generators" "ros-$DISTRO-robot-state-publisher" "ros-$DISTRO-rviz2"
)
NEEDS_APT=true
if [[ "$MACHINE" != x86_64 ]] && ! "$DRY_RUN"; then
  NEEDS_APT=false
  for package in "${APT_PACKAGES[@]}"; do
    if [[ "$(dpkg-query -W -f='${db:Status-Abbrev}' "$package" 2>/dev/null)" != 'ii ' ]]; then
      NEEDS_APT=true
      break
    fi
  done
fi
if "$NEEDS_APT"; then
  APT=(apt-get)
  DPKG=(dpkg)
  if [[ $EUID -ne 0 ]]; then
    if ! "$DRY_RUN" && ! command -v sudo >/dev/null; then
      echo 'sudo is required to install ROS build dependencies.' >&2
      exit 1
    fi
    APT=(sudo apt-get)
    DPKG=(sudo dpkg)
  fi
  if [[ "$MACHINE" != x86_64 ]]; then
    if "$DRY_RUN"; then
      run "${DPKG[@]}" --audit
    elif ! audit="$("${DPKG[@]}" --audit)" || [[ -n "$audit" ]]; then
      printf 'ROS build dependency %s is missing or unconfigured. Resolve the issues from %s --audit before retrying.\n' "$package" "${DPKG[*]}" >&2
      printf '%s\n' "$audit" >&2
      exit 1
    fi
  fi
  run "${APT[@]}" update
  run "${APT[@]}" install -y "${APT_PACKAGES[@]}"
fi
run env PYTHONNOUSERSITE=1 "$PYTHON" "$ROOT/scripts/ci/verify_release.py"
run "${PIP_ENV[@]}" "$PYTHON" "$ROOT/scripts/ci/install_wheels.py" --user
run "$PYTHON" -m pip check
# Run colcon with the same interpreter as the installed SDK and generated ROS bindings.
run bash -c 'source "$1" && cd "$2" &&
  exec "$3" -m colcon build --base-paths ros/src --build-base "$4" --install-base "$5" \
    --cmake-args -DCMAKE_BUILD_TYPE=Release -DPython3_EXECUTABLE="$3" -DPYTHON_EXECUTABLE="$3"' \
  _ "$UNDERLAY" "$ROOT" "$PYTHON" "$BUILD_BASE" "$INSTALL_BASE"
# Colcon can leave old ament_python metadata after a package version update.
# Clean only after a successful build and confirmed current entry points.
run "$PYTHON" "$ROOT/scripts/clean_ros_metadata.py" --root "$ROOT" --install-base "$INSTALL_BASE"
if ! "$DRY_RUN"; then
  source "$ROOT/scripts/ros_env.sh"
  "$PYTHON" "$ROOT/scripts/check_ros_install.py"
  echo 'Installation verified (no CAN). New terminal: source scripts/ros_env.sh'
fi
