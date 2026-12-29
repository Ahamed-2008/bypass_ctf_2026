#!/usr/bin/env bash
# Usage: LEDGER=/path/to/Marlenes_Ledger.json ./run_all.sh
# Solves the four calibration records, then notes 1-23 in order.
# Each note's answer is saved to a.json and becomes the key for the next page.
set -e
cd "$(dirname "$0")"
: "${LEDGER:=Marlenes_Ledger.json}"; export LEDGER
rm -f a.json n*.json
for n in $(seq -w 1 23); do
  echo "=== note $n ==="
  python3 "note$n.py" | grep -E '^(ANS|WRONG)' || true
done
echo "=== flag ==="
cat n24.json; echo
