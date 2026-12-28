"""Stage 2: open the 55 layers in order.

keystream = SHAKE256("CC" || layer:u32be || previous answers joined by LF), then zlib.
Each layer is a CSV; every row names a puzzle, and solvers/<puzzle_name>.py solves it.
"""
import contextlib, csv, hashlib, io, json, os, re, struct, sys, time, traceback, zlib
from census_core import read
import lib

HERE = os.path.dirname(os.path.abspath(__file__))
csv.field_size_limit(10**9)
layers = read()[3]

def open_layer(n, prev):
    c = layers[n-1]
    ks = hashlib.shake_256(b"CC" + struct.pack(">I", n) + prev.encode()).digest(len(c))
    try:
        return zlib.decompress(bytes(a ^ b for a, b in zip(c, ks))).decode()
    except zlib.error:
        sys.exit(f"layer {n} did not open: an answer in layer {n-1} is wrong")

def solve(name, files):
    path = os.path.join(HERE, "solvers", re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") + ".py")
    lib.FILES[:] = files; lib.ANSWER.clear()
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            exec(compile(open(path).read(), path, "exec"), {"__name__": "solver", "__file__": path})
    except Exception:
        sys.exit(f"{name} failed\n{log.getvalue()}\n{traceback.format_exc()}")
    if not lib.ANSWER:
        sys.exit(f"{name} gave no answer\n{log.getvalue()}")
    return lib.ANSWER[-1]

prev, book = open(sys.argv[1]).read(), {}
for n in range(1, len(layers)):
    got = []
    for r in csv.DictReader(io.StringIO(open_layer(n, prev))):
        t = time.time()
        got.append(solve(r["name"], json.loads(r["observations"])))
        book[f'{n}.{r["record"]} {r["name"]}'] = got[-1]
        print(f"[ok] {n}.{r['record']} {r['name']} ({time.time()-t:.1f}s)", flush=True)
    prev = "\n".join(got)
json.dump(book, open("answers.json", "w"), indent=1)
print("FLAG:", open_layer(len(layers), prev))
