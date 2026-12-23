#!/usr/bin/env bash
# Only configure interfaces in a new, private network namespace.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python="$(command -v python3)"
privileged=()
if [[ "$(id -u)" != 0 ]]; then privileged=(sudo); fi
"${privileged[@]}" unshare --mount --net --propagation private -- bash -eu -c '
    mount -t sysfs sysfs /sys
    ip link add vcan0 type vcan
    ip link add can0 type vxcan peer name peer0
    for dev in vcan0 can0 peer0; do ip link set "$dev" up; done
    uid="$1"; gid="$2"; home="$3"; py="$4"; shift 4
    exec setpriv --reuid "$uid" --regid "$gid" --clear-groups \
        env HOME="$home" PATH="$(dirname "$py"):/usr/sbin:/usr/bin:/sbin:/bin" PYTHONUTF8=1 \
        "$py" "$@"
' bash "$(id -u)" "$(id -g)" "$HOME" "$python" "$here/check_linux_can.py" "$@"
