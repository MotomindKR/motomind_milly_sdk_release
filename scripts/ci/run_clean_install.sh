#!/usr/bin/env bash
# Install like a new customer in a plain Ubuntu container. CI and the Docker smoke run this as root.
# Add only what every Ubuntu already has: anything more can hide a package the guide forgot.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
apt-get update
apt-get install -y --no-install-recommends sudo python3
if python3 -c 'import tkinter' 2>/dev/null; then
    echo 'tkinter must come from the SDK installer.' >&2
    exit 1
fi
useradd --create-home --shell /bin/bash milly-ci
echo 'milly-ci ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/milly-ci
runuser -u milly-ci -- env HOME=/home/milly-ci python3 scripts/ci/check_user_install.py --distro
