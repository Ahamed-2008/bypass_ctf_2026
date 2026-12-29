#!/usr/bin/env bash
# Usage: RESERVOIR=/path/to/The_Reservoir_Crossing.txt ./run_all.sh
# Python 3 standard library plus g++ (notes 10, 12, 15 and 20).
# Decrypted pages and compiled helpers go to ./work (override with WORK=...).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
export RESERVOIR="$(realpath "${RESERVOIR:-The_Reservoir_Crossing.txt}")"
export PYTHONPATH="$here" PYTHONDONTWRITEBYTECODE=1
work="${WORK:-$here/work}"; mkdir -p "$work"; cd "$work"
python3 "$here/solve_p1.py"               # register -> token (solve_n1.py has it built in)
for n in $(seq 1 20); do
  echo "=== note $n ==="
  python3 "$here/solve_n$n.py"            # solves note n, writes page_{n+1}.json
done
