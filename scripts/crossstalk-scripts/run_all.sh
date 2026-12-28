#!/usr/bin/env bash
# Usage: PCAP=capture.pcap DUMP=dump.bin ./run_all.sh
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
PCAP="${PCAP:-capture.pcap}"
DUMP="${DUMP:-dump.bin}"

python3 "$here/inspect_pcap.py" "$PCAP"
echo
python3 "$here/solve.py" "$PCAP" "$DUMP"
