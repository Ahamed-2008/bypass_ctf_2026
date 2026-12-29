#!/usr/bin/env bash
# CVM=/path/to/Hollow_Automaton.cvm ./run_all.sh
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
export CVM="$(realpath "${CVM:-Hollow_Automaton.cvm}")"
export PYTHONPATH="$here"
work="${WORK:-$here/work}"; mkdir -p "$work"; rm -f "$work/ans.json"
g++ -O3 -w -o "$work/qap" "$here/qap.cpp"
cd "$work"
python3 "$here/recover_dispatch.py" dispatch.txt
python3 "$here/archive.py"
for f in "$here"/stages/stage_*.py; do
  n="$(basename "$f" .py)"
  python3 "$f" > "$n.log" 2>&1 || { echo "FAILED: $n (see $work/$n.log)"; exit 1; }
  echo "[ok] $n"
done
grep -h '^FLAG' stage_54.log
