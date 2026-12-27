#!/usr/bin/env bash
# 서버의 설치된 엔진과 소비자 잠금 맵을 사용하는 독립 실행기.
set -euo pipefail
scripts=$(dirname "$(realpath "$0")")
workspace=$(realpath "$scripts/../../../../..")
cd "$workspace/slime-server"
export SLIME_MAP_ASSET_ROOT="$workspace/slime-assets/assets/maps"
export PYTHONPATH="$PWD:$scripts"
exec .venv/bin/python -B "$scripts/field_simulation.py" "$@"
