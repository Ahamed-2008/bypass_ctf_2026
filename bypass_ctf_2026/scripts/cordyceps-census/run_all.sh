#!/usr/bin/env bash
# CENSUS=/path/to/Cordyceps_Census.csv ./run_all.sh
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
export CENSUS="$(realpath "${CENSUS:-Cordyceps_Census.csv}")"
export PYTHONPATH="$here" PYTHONDONTWRITEBYTECODE=1
work="${WORK:-$here/work}"; mkdir -p "$work"
g++ -O3 -w -o "$work/qap" "$here/qap.cpp"
cd "$work"
python3 "$here/recover_dispatch.py" dispatch.txt
python3 "$here/solve_archive.py" dispatch.txt
