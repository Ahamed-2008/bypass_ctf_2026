#!/usr/bin/env bash
# Solves every offline circuit and prints the final cutoff code.
# The nine live rounds need a browser: see live_rounds.js.
set -euo pipefail
cd "$(dirname "$0")"
python3 solve.py
