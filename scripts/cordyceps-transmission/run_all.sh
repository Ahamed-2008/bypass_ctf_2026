#!/usr/bin/env bash
# Cordyceps Transmission - full solve chain.
# Place the challenge file next to these scripts (or pass DAT=/path/to/file).
#   DAT=Cordyceps_Transmission.dat ./run_all.sh
set -e
DAT="${DAT:-Cordyceps_Transmission.dat}"

python3 -I d.py "$DAT"              # Layer A: decode 11 ECC records -> token -> archive (layer1.bin)
python3 e.py >/dev/null            # Layer B: Berlekamp-Welch dispatch; writes folio 1 (r1.json)

for n in $(seq 1 18); do
  python3 "s${n}.py" >/dev/null    # solve folio n -> a${n}.txt (two canonical answers, LF-joined)
  python3 show.py $((n+1)) >/dev/null   # decrypt next folio using a${n}.txt -> r$((n+1)).json
done
python3 s19.py >/dev/null          # folio 19 -> a19.txt

echo -n "FLAG: "
python3 show.py 20                 # folio 20 plaintext is the flag
