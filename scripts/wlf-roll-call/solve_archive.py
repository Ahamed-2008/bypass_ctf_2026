import base64
import csv
import hashlib
import hmac
import json
import struct
import zlib

import chain


def extract_archive(token_str=None, out_path="WLF_Roll_Call_restored.csv"):
    rows = chain.load_rows()
    meta = json.loads(rows[("archive", 0)])
    if token_str is None:
        token_str = chain.load_cache()["pages"]["36"]
    key = hashlib.sha256(token_str.encode("ascii")).digest()
    nonce = bytes.fromhex(meta["nonce"])

    b64_parts = [rows[("archive_data", i)] for i in range(7)]
    ct = base64.b64decode("".join(b64_parts))

    stream = bytearray()
    counter = 0
    while len(stream) < len(ct):
        block = hmac.new(key, nonce + struct.pack(">I", counter), hashlib.sha256).digest()
        stream.extend(block)
        counter += 1

    xored = bytes(c ^ s for c, s in zip(ct, stream[: len(ct)]))
    plain = zlib.decompress(xored)
    sha = hashlib.sha256(plain).hexdigest()
    assert len(plain) == meta["bytes"], f"Size mismatch: {len(plain)} != {meta['bytes']}"
    assert sha == meta["sha256"], f"SHA256 mismatch: {sha} != {meta['sha256']}"

    with open(out_path, "wb") as f:
        f.write(plain)
    return out_path


def solve_sudoku(board):
    n = 9
    dom = [[{board[r][c]} if board[r][c] else set(range(1, 10)) for c in range(n)] for r in range(n)]
    groups = []
    for r in range(n):
        groups.append([(r, c) for c in range(n)])
    for c in range(n):
        groups.append([(r, c) for r in range(n)])
    for br in range(0, n, 3):
        for bc in range(0, n, 3):
            groups.append([(br + dr, bc + dc) for dr in range(3) for dc in range(3)])
    peers = [[set() for _ in range(n)] for _ in range(n)]
    for g in groups:
        for r, c in g:
            for r2, c2 in g:
                if (r2, c2) != (r, c):
                    peers[r][c].add((r2, c2))

    def propagate(d):
        changed = True
        while changed:
            changed = False
            for r in range(n):
                for c in range(n):
                    if not d[r][c]:
                        return False
                    if len(d[r][c]) == 1:
                        v = next(iter(d[r][c]))
                        for r2, c2 in peers[r][c]:
                            if v in d[r2][c2]:
                                d[r2][c2] = d[r2][c2] - {v}
                                changed = True
                                if not d[r2][c2]:
                                    return False
            for g in groups:
                for v in range(1, 10):
                    places = [(r, c) for r, c in g if v in d[r][c]]
                    if not places:
                        return False
                    if len(places) == 1:
                        r, c = places[0]
                        if len(d[r][c]) > 1:
                            d[r][c] = {v}
                            changed = True
        return True

    sols = []

    def bt(d):
        d = [[set(s) for s in row] for row in d]
        if not propagate(d):
            return
        best = None
        for r in range(n):
            for c in range(n):
                if len(d[r][c]) > 1:
                    if best is None or len(d[r][c]) < len(d[best[0]][best[1]]):
                        best = (r, c)
        if best is None:
            sols.append([[next(iter(d[r][c])) for c in range(n)] for r in range(n)])
            return
        r, c = best
        for v in sorted(d[r][c]):
            d2 = [[set(s) for s in row] for row in d]
            d2[r][c] = {v}
            bt(d2)

    bt(dom)
    return sols


def recover_dispatch(restored_csv="WLF_Roll_Call_restored.csv"):
    grid_rows = {}
    glyphs = {}
    with open(restored_csv, "r", encoding="utf-8") as f:
        r = csv.reader(f)
        next(r)
        for t, idx, val in r:
            if t == "grid":
                grid_rows[int(idx)] = [int(ch) for ch in val]
            elif t == "glyph":
                glyphs[int(idx)] = json.loads(val)
    board = [grid_rows[i] for i in range(9)]
    sols = solve_sudoku(board)
    assert len(sols) == 1
    sol = sols[0]
    return "".join(glyphs[i][2][sol[glyphs[i][0]][glyphs[i][1]] - 1] for i in sorted(glyphs))


if __name__ == "__main__":
    path = extract_archive()
    print("Restored:", path)
    print("Dispatch:", recover_dispatch(path))
