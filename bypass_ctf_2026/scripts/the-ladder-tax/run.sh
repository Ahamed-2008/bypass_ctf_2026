#!/usr/bin/env bash
# Put The_Ladder_Tax.png next to this script. Needs python3, numpy, Pillow, g++.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p work/out
for s in 01_frames 02_residuals 03_cells_and_text_plane 04_walsh_shards 05_join_shards 06_radon_grid; do
  echo "== $s"; python3 "$s.py"
done
echo "== 07_route"; g++ -O2 -o work/route 07_route.cpp && ./work/route work/M.txt > work/path.json
echo "== 08_open_envelope"; python3 08_open_envelope.py
echo "== 09_hnp_lattice"; python3 09_hnp_lattice.py
