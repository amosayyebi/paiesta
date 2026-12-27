#!/bin/sh
set -eu
if ! command -v python3 >/dev/null || ! python3 -c 'import sys, ensurepip; assert sys.version_info >= (3, 12)' || ! command -v curl >/dev/null; then
    sudo apt-get update
    sudo apt-get install -y python3 python3-venv curl libgomp1 libstdc++6
fi
exec python3 "$(dirname "$0")/install_local.py" "$@"
