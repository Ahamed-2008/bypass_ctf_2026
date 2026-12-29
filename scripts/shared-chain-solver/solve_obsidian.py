"""Obsidian Lattice. Usage: python3 solve_obsidian.py Obsidian_Lattice.json [dump_dir]

The opening dispatch comes from obsidian-lattice/c0.py (two polynomial pairs mod 65539).
"""
import json, os, re, shutil, subprocess, sys, tempfile
from chain_runner import HERE, as_files, keystream_open, run

archive = json.load(open(sys.argv[1]))["archive"]
entries = [bytes.fromhex(x) for x in archive["entries"]]


def dispatch():
    src = os.path.join(HERE, "..", "obsidian-lattice")
    with tempfile.TemporaryDirectory() as tmp:
        for f in ("c0.py", "modlib.py"):
            shutil.copy(os.path.join(src, f), tmp)
        shutil.copy(sys.argv[1], os.path.join(tmp, "a.json"))
        out = subprocess.run([sys.executable, "c0.py"], cwd=tmp, capture_output=True, text=True, check=True).stdout
    return re.search(r"DISPATCH-[0-9A-F]{48}", out).group()


def parse(plain):
    return [(c["record"], c["specification"], as_files(c["observations"])) for c in json.loads(plain)["cryptograms"]]


d = dispatch()
print("dispatch:", d)
run(len(entries), d, lambda n, prev: keystream_open(b"OL", n, prev, entries[n - 1]), parse, *sys.argv[2:3])
