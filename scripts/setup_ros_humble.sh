#!/usr/bin/env bash
exec bash "$(dirname "${BASH_SOURCE[0]}")/setup_ros_linux.sh" humble "$@"
