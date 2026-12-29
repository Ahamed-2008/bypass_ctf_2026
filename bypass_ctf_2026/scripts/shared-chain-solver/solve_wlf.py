"""WLF Roll Call, inner chain. Usage: python3 solve_wlf.py WLF_Roll_Call.csv [dump_dir] [token]

The token is the plaintext of outer page 36 (../wlf-roll-call/solve_outer.py recovers it).
"""
import base64, collections, csv, hashlib, hmac, io, json, sys, zlib
from chain_runner import as_files, keystream_open, run

csv.field_size_limit(10**9)
TOKEN = sys.argv[3] if len(sys.argv) > 3 else "f100ed2f81cdd4ee66b0ff44fa386ae2e4d5b94ae5de6074bc848ed94c0e2ba3"


def rows(text):
    return {(t, i): v for t, i, v in list(csv.reader(io.StringIO(text)))[1:]}


def inner():
    outer = rows(open(sys.argv[1], encoding="utf-8").read())
    meta = json.loads(outer["archive", "0"])
    ct = base64.b64decode("".join(outer["archive_data", str(i)] for i in range(7)))
    key, nonce = hashlib.sha256(TOKEN.encode()).digest(), bytes.fromhex(meta["nonce"])
    ks = b"".join(hmac.digest(key, nonce + i.to_bytes(4, "big"), "sha256") for i in range(len(ct) // 32 + 1))
    plain = zlib.decompress(bytes(a ^ b for a, b in zip(ct, ks)))
    assert hashlib.sha256(plain).hexdigest() == meta["sha256"]
    return rows(plain.decode())


def sudoku(g):
    best = None
    for r in range(9):
        for c in range(9):
            if not g[r][c]:
                used = set(g[r]) | {g[k][c] for k in range(9)}
                used |= {g[r//3*3 + a][c//3*3 + b] for a in range(3) for b in range(3)}
                free = [d for d in range(1, 10) if d not in used]
                if best is None or len(free) < len(best[2]):
                    best = r, c, free
    if best is None:
        yield [row[:] for row in g]
        return
    r, c, free = best
    for d in free:
        g[r][c] = d
        yield from sudoku(g)
    g[r][c] = 0


table = inner()
(solved,) = sudoku([[int(x) for x in table["grid", str(r)]] for r in range(9)])
glyphs = [json.loads(table["glyph", str(i)]) for i in range(sum(t == "glyph" for t, _ in table))]
dispatch = "".join(symbols[solved[r][c] - 1] for r, c, symbols in glyphs)
layers = collections.defaultdict(dict)
for (t, i), v in table.items():
    if t == "archive":
        n, part, _ = map(int, i.split(":"))
        layers[n][part] = v


def parse(plain):
    return [(r["name"], r.get("specification", ""), as_files(json.loads(r["observations"])))
            for r in csv.DictReader(io.StringIO(plain.decode()))]


print("dispatch:", dispatch)
run(len(layers), dispatch,
    lambda n, prev: keystream_open(b"WC", n, prev, base64.b64decode("".join(layers[n][p] for p in sorted(layers[n])))),
    parse, *sys.argv[2:3])
