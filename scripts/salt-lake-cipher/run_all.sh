#!/usr/bin/env bash
# Salt Lake Cipher - full solve. Put Salt_Lake_Cipher.json in stage1_notebook/ first.
# Needs: python3, numpy, ortools  (pip install numpy ortools)
set -e
here="$(cd "$(dirname "$0")" && pwd)"

cd "$here/stage1_notebook"
[ -f Salt_Lake_Cipher.json ] || { echo "Put Salt_Lake_Cipher.json in stage1_notebook/"; exit 1; }
for n in $(seq 1 44); do python3 "s${n}.py" >/dev/null; done   # A01..A44 chain -> p45 (token) + inner.json
python3 in1.py >/dev/null                                       # split polynomial streams -> disp.bin

cd "$here/stage2_folios"
cp "$here/stage1_notebook/inner.json" "$here/stage1_notebook/disp.bin" .
echo -n "FLAG: "
python3 go.py 1 | tail -1                                       # folios 1..18, then TERMINAL = flag
