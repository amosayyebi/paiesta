#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
export PAYESTA_ROOT="$root"
if [ -f "$root/runtime-location.txt" ]; then
    export PAIESTA_LLAMA_SERVER="$root/$(cat "$root/runtime-location.txt")"
fi
port=8892
runtime_port=9931
print_token=0
preview=0
while [ "$#" -gt 0 ]; do
    case "$1" in
        --preview) preview=1; shift ;;
        --print-token) print_token=1; shift ;;
        --port) port="$2"; shift 2 ;;
        --runtime-port) runtime_port="$2"; shift 2 ;;
        *) printf 'Unknown option: %s\n' "$1" >&2; exit 2 ;;
    esac
done
if [ "$preview" -eq 1 ]; then
    export PAYESTA_DATA_DIR="$root/data/preview"
    [ "$runtime_port" != 9931 ] || runtime_port=19931
fi
export PAIESTA_INFERENCE_PORT="$runtime_port"
export PAIESTA_CORE_API_PORT="$port"
python="$root/.venv-mcp1/bin/python"
[ -x "$python" ] || python=python3
if [ "$print_token" -eq 1 ]; then
    exec "$python" "$root/scripts/core_api.py" --print-token
fi
printf 'Paiesta Workspace: http://127.0.0.1:%s/\n' "$port"
exec "$python" "$root/scripts/core_api.py" --port "$port"
