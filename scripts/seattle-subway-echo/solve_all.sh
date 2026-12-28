#!/bin/bash
# Usage: ./solve_all.sh /path/to/Seattle_Subway_Echo.wav [workdir]
set -e
H=$(cd "$(dirname "$0")" && pwd); WAV=$1; W=${2:-$(mktemp -d)}; mkdir -p "$W"; rm -f "$W/ans.json"
py(){ python3 -I "$@"; }
echo "[*] layer 1: de-echo + decrypt bDAT"; py "$H/b.py" "$WAV" "$W"
echo "[*] layer 2: dispatch";              py "$H/c.py" "$W/layer1.bin"
py "$H/drv.py" "$W/layer1.bin" "$W/ans.json" "$W"
for i in $(seq 1 18); do
  case $i in
    13) py "$H/s13.py" "$W/stage13.json" "$W/cap13.npy" >/dev/null
        A=$(py "$H/s13b.py" "$W/stage13.json" "$W/cap13.npy" "$W/cap13.npy.a1.json") ;;
    18) py "$H/t18.py" "$W/stage18.json" "$W/s18"
        A=$(py "$H/s18.py" "$W/stage18.json" "$W/s18") ;;
    *)  A=$(py "$H/s$i.py" "$W/stage$i.json") ;;
  esac
  py -c "import json,sys,os;f=sys.argv[1];a=json.load(open(f)) if os.path.exists(f) else {};a[sys.argv[2]]=json.loads(sys.argv[3]);json.dump(a,open(f,'w'))" "$W/ans.json" "$i" "$A"
  echo "[+] stage $i: $(py "$H/drv.py" "$W/layer1.bin" "$W/ans.json" "$W")"
done
