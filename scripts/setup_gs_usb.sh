#!/usr/bin/env bash
set -euo pipefail

log() { printf '[gs_usb] %s\n' "$*"; }
die() { printf '[gs_usb] %s\n' "$*" >&2; exit 1; }
skip() { log "Skipped. $*"; exit 0; }

driver_active() {
  [[ -d "$sysfs/module/gs_usb" || -d "$sysfs/bus/usb/drivers/gs_usb" ]]
}

driver_builtin() {
  [[ -r "$modules_dir/modules.builtin" ]] &&
    grep -qE '(^|/)gs_usb\.ko$' "$modules_dir/modules.builtin"
}

require_commands() {
  local command
  for command in "$@"; do
    command -v "$command" >/dev/null ||
      die "Missing command $command. Install the required tools for your running Jetson kernel and retry."
  done
}

installed_module() {
  modinfo -k "$release" -n gs_usb 2>/dev/null && return
  [[ -d "$modules_dir" ]] || return 0
  find "$modules_dir" \( -type f -o -type l \) \( -name gs_usb.ko -o -name gs_usb.ko.gz \
    -o -name gs_usb.ko.xz -o -name gs_usb.ko.zst \) -print
}

verify_module() {
  local module=$1 vermagic
  [[ -f "$module" ]] || die "Cannot find the gs_usb module at $module."
  vermagic=$(modinfo -F vermagic "$module") || die "Cannot read vermagic from $module."
  [[ "${vermagic%% *}" == "$release" ]] ||
    die "Module $module has vermagic '$vermagic'. Expected kernel $release."
}

as_root() {
  if (( EUID != 0 )); then
    require_commands sudo
    sudo "$@"
  else
    "$@"
  fi
}

load_module() {
  driver_active && return 0
  require_commands modprobe
  if [[ ${1:-} == --refresh-index ]]; then
    require_commands depmod
    as_root depmod -a "$release" || die "Cannot refresh the module index for $release."
  fi
  as_root modprobe gs_usb || die "Cannot load gs_usb for $release. Check the kernel log."
  driver_active || die "gs_usb did not appear in sysfs after modprobe."
}

use_installed_module() {
  local module=$1
  [[ "$module" == "(builtin)" ]] && skip "gs_usb is built into the running kernel."
  [[ "$module" != *$'\n'* ]] || die "Multiple unindexed gs_usb modules found for $release."
  verify_module "$module"
  if modinfo -k "$release" -n gs_usb >/dev/null 2>&1; then
    load_module
  else
    load_module --refresh-index
  fi
  log "Loaded the existing gs_usb module for $release."
}

download_source() {
  python3 - "$1" <<'PY'
import hashlib
from pathlib import Path
import sys
from urllib.request import urlopen

url = 'https://raw.githubusercontent.com/gregkh/linux/v5.15.220/drivers/net/can/usb/gs_usb.c'
expected = 'be82f253b2435af8849de6daf3ee1186c2c11fe44979259254ae52196ab6f211'

try:
    with urlopen(url, timeout=30) as response:
        source = response.read(1024 * 1024)
    if hashlib.sha256(source).hexdigest() != expected:
        sys.exit('[gs_usb] Downloaded gs_usb source failed SHA-256 verification.')
    Path(sys.argv[1]).write_bytes(source)
except OSError as error:
    sys.exit(f'[gs_usb] Could not download gs_usb source. {error}')
PY
}

install_module() {
  local release=$1 modules_dir=$2 sysfs=$3 candidate=$4 module staged target
  exec 9<"$modules_dir"
  flock -x 9

  driver_active && skip "gs_usb is already active."
  driver_builtin && skip "gs_usb is built into the running kernel."
  module=$(installed_module) || die "Cannot inspect installed modules for $release."
  if [[ -n "$module" ]]; then
    use_installed_module "$module"
    return
  fi

  target="$modules_dir/updates/gs_usb.ko"
  mkdir -p -- "${target%/*}"
  staged=$(mktemp "${target%/*}/.gs_usb.XXXXXX")
  trap "$(printf 'finish_install "$?" %q %q %q' "$staged" "$target" "$release")" EXIT
  trap 'exit 1' HUP INT TERM

  install -m 0644 -- "$candidate" "$staged" || die "Cannot stage gs_usb for $release."
  ln -T -- "$staged" "$target" || die "Cannot add $target. Check whether another installer created it."
  verify_module "$target"
  load_module --refresh-index
  log "Installed and loaded gs_usb for $release."
}

finish_install() {
  local status=$1 staged=$2 target=$3 release=$4
  if (( status != 0 )) && [[ "$staged" -ef "$target" ]]; then
    if ! rm -f -- "$target" || ! depmod -a "$release"; then
      printf '[gs_usb] Could not roll back the module installation at %s.\n' "$target" >&2
    fi
  fi
  rm -f -- "$staged"
  exit "$status"
}

build_only=false
case "$#" in
  0) ;;
  1) [[ "$1" == --build-only ]] || die "Usage: bash scripts/setup_gs_usb.sh [--build-only]"
     build_only=true ;;
  *) die "Usage: bash scripts/setup_gs_usb.sh [--build-only]" ;;
esac

[[ "$(uname -s)" == Linux && "$(uname -m)" == aarch64 ]] || skip "Requires Linux ARM64."
release=$(uname -r)
[[ "$release" == 5.15.*-tegra ]] || skip "Requires a 5.15-tegra kernel."

sysfs=/sys
l4t_release=/etc/nv_tegra_release
compatible="$sysfs/firmware/devicetree/base/compatible"
modules_dir="/lib/modules/$release"

[[ -r "$l4t_release" ]] && grep -qE '^# R36([[:space:]]|$)' "$l4t_release" ||
  skip "Requires JetPack 6 (L4T R36)."
[[ -r "$compatible" ]] && grep -aqE 'nvidia,tegra[0-9]+' "$compatible" ||
  skip "No Jetson device tree is visible."

if ! "$build_only"; then
  adapter_found=false
  for device in "$sysfs"/bus/usb/devices/*; do
    [[ -r "$device/idVendor" && -r "$device/idProduct" ]] || continue
    if [[ "$(< "$device/idVendor")" == 1d50 && "$(< "$device/idProduct")" == 606f ]]; then
      adapter_found=true
      break
    fi
  done
  "$adapter_found" || skip "No supported USB-CAN adapter (1d50:606f) is visible."

  driver_active && skip "gs_usb is already active."
  driver_builtin && skip "gs_usb is built into the running kernel."
  require_commands modinfo
  module=$(installed_module) || die "Cannot inspect installed modules for $release."
  if [[ -n "$module" ]]; then
    use_installed_module "$module"
    exit 0
  fi
fi

(( EUID != 0 )) || die "Run this script as a regular user to build gs_usb."
require_commands python3 make gcc modinfo
headers="$modules_dir/build"
for header in include/config/kernel.release include/config/auto.conf include/generated/autoconf.h Module.symvers; do
  [[ -r "$headers/$header" ]] ||
    die "Prepared headers for $release are required. Missing $headers/$header."
done
headers_release=$(< "$headers/include/config/kernel.release")
[[ "$headers_release" == "$release" ]] ||
  die "Headers at $headers are for $headers_release. Expected $release."

work_dir=$(mktemp -d)
trap 'status=$?; rm -rf -- "$work_dir"; exit "$status"' EXIT
trap 'exit 1' HUP INT TERM
log "Building gs_usb for $release."
download_source "$work_dir/gs_usb.c"
printf 'obj-m := gs_usb.o\n' > "$work_dir/Makefile"
make -C "$headers" M="$work_dir" modules ||
  die "External gs_usb build failed. Check prepared headers and build tools for $release."
candidate="$work_dir/gs_usb.ko"
verify_module "$candidate"

if "$build_only"; then
  log "Built and verified gs_usb for $release."
  exit 0
fi

require_commands sudo flock depmod modprobe
root_functions=$(declare -f log die skip driver_active driver_builtin require_commands installed_module as_root \
  verify_module load_module use_installed_module install_module finish_install)
sudo bash -c "set -euo pipefail
$root_functions
install_module \"\$@\"" setup_gs_usb "$release" "$modules_dir" "$sysfs" "$candidate"
