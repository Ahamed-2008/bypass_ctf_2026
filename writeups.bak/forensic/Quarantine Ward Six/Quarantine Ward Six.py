#!/usr/bin/env python3
"""Quarantine Ward Six (BYPASS CTF) - database to flag.

Usage: python3 "Quarantine Ward Six.py" [Quarantine_Ward_Six.sqlite]
Python 3 standard library only.
"""
import base64, hashlib, heapq, hmac, json, random, sqlite3, struct, sys, time, zlib
from collections import Counter, defaultdict
from fractions import Fraction as Fr
from functools import lru_cache
from itertools import combinations, permutations, product

sha = lambda b: hashlib.sha256(b.encode() if isinstance(b, str) else b).hexdigest()
crc = lambda b: zlib.crc32(b.encode() if isinstance(b, str) else b)
mode = lambda it: Counter(it).most_common(1)[0][0]
compact_json = lambda o: json.dumps(o, separators=(",", ":")).encode()
ZERO = "0" * 64
SOLVERS = []
def note(f): SOLVERS.append(f); return f

# Rebuild the committed patient records and hash them into the first token.
def rebuild(path):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    rows = db.execute("select id, generation, before, after, patch, crc from patient").fetchall()
    good = [r for r in rows if zlib.crc32(r[4].encode()) == r[5]]
    print(f"[*] {len(rows)} revisions, {len(good)} pass CRC32, {len(rows) - len(good)} thrown out")

    # (id, after) -> {(before, patch)}; the set also drops exact duplicates
    prev = {}
    for pid, _, before, after, patch, _ in good:
        prev.setdefault((pid, after), set()).add((before, patch))

    def replay(chain):
        cells = None
        for patch, after in chain:
            op = json.loads(patch)
            if op[0] == "base": cells = list(op[1])
            else: cells[op[1]] += op[2]
            if sha(compact_json(cells)) != after: return None
        return cells

    def walk(pid, h, tail, seen):
        if h == ZERO:
            yield tail
            return
        for before, patch in prev.get((pid, h), ()):
            if before not in seen:
                yield from walk(pid, before, [(patch, h)] + tail, seen | {before})

    final, used = [], 0
    for pid, terminal in sorted(db.execute("select id, terminal from commits")):
        ok = [(c, ch) for ch in walk(pid, terminal, [], {terminal}) if (c := replay(ch))]
        assert ok and len({tuple(c) for c, _ in ok}) == 1, pid
        final.append([pid, ok[0][0]]); used += len(ok[0][1])
    print(f"[*] {len(final)} patients rebuilt from {used} real revisions")
    return sha(compact_json(final))

# Notebook cipher: SHA-256 key, HMAC-SHA256 counter keystream, zlib.
def unseal(book, n, answer):
    page = book["pages"][n - 1]
    body = base64.b64decode(page["body"])
    key = hashlib.sha256(answer.encode() + bytes.fromhex(book["salt"])).digest()
    ks = b"".join(hmac.new(key, struct.pack(">HI", n, c), "sha256").digest()
                  for c in range(len(body) // 32 + 1))
    plain = zlib.decompress(bytes(a ^ b for a, b in zip(body, ks)))
    assert sha(plain) == page["sha256"]
    return plain

def only(files): return next(iter(files.values()))["json"]
def raw(f): return base64.b64decode(f["base64"])
def slice256(data, card):
    data = data[:card["size"]]
    assert sha(data) == card["archive_sha256"]
    return data[256:304].decode()

# Note 1: undo clock skew, pair payments with credits, recompute balances.
@note
def ledger(files):
    bal, clr, mer = (files[k]["json"] for k in ("balances.json", "clearing.json", "merchant.json"))
    uniq = lambda l: list({x["id"]: x for x in l}.values())
    offs = defaultdict(list)
    for c in clr["clock_calibration"]: offs[c["terminal"]].append(c["raw"] - c["trusted"])
    offs = {k: mode(v) for k, v in offs.items()}
    def conv(rate, amt):
        n, d = clr["rates"][rate]; return (2 * n * amt + d) // (2 * d)
    groups = defaultdict(lambda: ([], []))
    for p in uniq(mer["events"]):
        groups[p["terminal"], p["auth"], p["rate"], conv(p["rate"], p["minor"])][0].append(p)
    for c in uniq(clr["credits"]):
        groups[c["terminal"], c["auth"], c["rate"], c["settled_minor"]][1].append(c)
    b, dest = Counter(bal["opening"]), {}
    for ps, cs in groups.values():
        assert len(ps) == len(cs)
        for p, c in zip(sorted(ps, key=lambda x: x["time"]), sorted(cs, key=lambda x: x["raw_time"])):
            assert c["raw_time"] - offs[c["terminal"]] - p["time"] in (0, 1)
            dest[p["id"]] = p, c["destination"]
            b[p["source"]] -= p["minor"]; b[c["destination"]] += c["settled_minor"]
    for r in uniq(mer["refunds"]):
        p, d = dest[r["payment"]]
        b[p["source"]] += r["minor"]; b[d] -= conv(p["rate"], r["minor"])
    return ",".join(f"{k}:{v - b[k]}" for k, v in sorted(bal["reported_close"].items()) if v != b[k])

# Note 2: join halves by time window, prove each pair with the header digest.
@note
def journal_halves(files):
    H = files["headers.json"]["json"]; offs = defaultdict(list)
    for c in H["clock_calibration"]: offs[c["medium"]].append(c["raw"] - c["trusted"])
    near = lambda m, t: [f["fragment"] for f in files[m + ".json"]["json"]["fragments"]
                         if abs(f["raw_time"] - mode(offs[m]) - t) <= 2]
    ok = {}
    for h in H["headers"]:
        for a, b in product(near("amber", h["time"]), near("obsidian", h["time"])):
            if sha(f"{h['id']}|{h['sequence']}|{h['time']}|{a + b}|{h['parent']}") == h["digest"]:
                ok[h["digest"]] = h, a + b
    cur, chain = H["terminal"], []
    while cur != H["genesis"]: chain.insert(0, ok[cur]); cur = ok[cur][0]["parent"]
    return ",".join(h["id"] for h, _ in chain) + "|" + sha("".join(p for _, p in chain))

# Note 3: run lengths -> move-to-front -> inverse BWT, CRC picks the row.
@note
def weaves(files):
    card = files["archive-card.json"]["json"]
    start = {w["index"]: mode(w["observations"]) for w in files["codec-calibration.json"]["json"]["witnesses"]}
    ok = {}
    for f in files.values():
        if "base64" not in f: continue
        b = raw(f); want, size, parent = struct.unpack(">IHB", b[:7])
        table, out = [start[i] for i in range(95)], []
        for cnt, idx in zip(b[7::2], b[8::2]):
            if not cnt or idx >= 95: break
            for _ in range(cnt):
                ch = table.pop(idx); table.insert(0, ch); out.append(ch)
        if len(out) != size: continue
        order = sorted(range(size), key=lambda i: (out[i], i))
        for row in range(size):
            p, msg = row, []
            for _ in range(size): p = order[p]; msg.append(out[p])
            if crc(bytes(msg)) == want: ok[want] = parent, bytes(msg).decode()
    cur, msg = card["terminal_crc32"], []
    while True:
        parent, text = ok[cur]; msg.insert(0, text[3:])
        if len(msg) == card["parts"]: break
        cur = next(c for c, (_, t) in ok.items() if c & 255 == parent and int(t[:2]) == int(text[:2]) - 1)
    assert sha("".join(msg)) == card["archive_sha256"]
    return "".join(msg)

# Note 4: prune prefix-free lexeme candidates, branch only if needed.
@note
def dictionary(files):
    lex, ins = files["compound-lexicon.json"]["json"], files["long-inscription.json"]["json"]
    ex, syms = [(x["gloss"], x["encoded"]) for x in lex["examples"]], lex["symbols"]
    cuts = lambda s: [(s[:a], s[a:a+b], s[a+b:]) for a in (2,3,4) for b in (2,3,4) if 2 <= len(s)-a-b <= 4]
    clash = lambda a, b: a.startswith(b) or b.startswith(a)
    def prune(D):
        changed = True
        while changed:
            changed = False
            for g, s in ex:
                fit = [t for t in cuts(s) if all(t[i] in D[g[i]] for i in range(3)) and
                       all(t[i] == t[j] if g[i] == g[j] else not clash(t[i], t[j]) for i in range(3) for j in range(i))]
                for i in range(3):
                    n = D[g[i]] & {t[i] for t in fit}
                    if not n: return None
                    if n != D[g[i]]: D[g[i]] = n; changed = True
            for y in syms:
                if len(D[y]) > 1: continue
                v = next(iter(D[y]))
                for z in syms:
                    n = {q for q in D[z] if z == y or not clash(q, v)}
                    if not n: return None
                    if n != D[z]: D[z] = n; changed = True
        return D
    def search(D):
        if not (D := prune(D)): return
        todo = [y for y in syms if len(D[y]) > 1]
        if not todo: yield {y: next(iter(D[y])) for y in syms}; return
        y = min(todo, key=lambda y: len(D[y]))
        for v in D[y]: yield from search({**{k: set(w) for k, w in D.items()}, y: {v}})
    for sol in search({y: {t[i] for g, s in ex for i in range(3) if g[i] == y for t in cuts(s)} for y in syms}):
        back, s, out = {v: k for k, v in sol.items()}, ins["encoded"], ""
        while s:
            n = next((n for n in (2,3,4) if s[:n] in back), None)
            if n is None: break
            out += back[s[:n]]; s = s[n:]
        if crc(out) == ins["crc32"]: return out + "|" + ",".join(sol[y] for y in syms)

# Note 5: the slot sums confine each group to its own block of four slots.
@note
def chronology(files):
    data = only(files); groups = sorted(data["groups"], key=lambda g: g["slot_sum"])
    def go(k, order):
        if k == 6:
            if crc(",".join(order)) == data["order_crc32"]: yield ",".join(order)
            return
        mem = sorted(groups[k]["members"])
        for q in permutations(mem):
            if sum((mem.index(x) + 1) * (4*k + i) for i, x in enumerate(q)) != groups[k]["weighted"]: continue
            n = order + list(q)
            if all(b not in n or a in n[:n.index(b)] for a, b in data["precedence"]): yield from go(k + 1, n)
    return next(go(0, []))

# Note 6: best-first search on edit distance to all nine copies.
@note
def inscriptions(files):
    data = only(files); N = data["original_length"]
    def ed(a, b):
        p = list(range(len(b) + 1))
        for i, x in enumerate(a, 1):
            q = [i]
            for j, y in enumerate(b, 1): q.append(min(p[j] + 1, q[-1] + 1, p[j-1] + (x != y)))
            p = q
        return p[-1]
    def repair(r):
        cp = r["copies"]; seen = set(cp); abc = set("".join(cp))
        cost = lambda s: sum(d + 10 * max(0, d - 2) for d in (ed(s, c) for c in cp))
        heap = [(cost(s), s) for s in cp]; heapq.heapify(heap)
        while heap:
            _, s = heapq.heappop(heap); L = range(len(s))
            if len(s) == N and crc(s) == r["crc32"] and all(ed(s, c) <= 2 for c in cp): return s
            for t in ({s[:i] + s[i+1:] for i in L} | {s[:i] + a + s[i+1:] for i in L for a in abc} |
                      {s[:i] + a + s[i:] for i in range(len(s) + 1) for a in abc}) - seen:
                if abs(len(t) - N) <= 1: seen.add(t); heapq.heappush(heap, (cost(t), t))
    return "".join(repair(r) for r in sorted(data["records"], key=lambda r: r["index"]))

# Note 7: exact memoised search over (progress, job ready, machine ready).
@note
def job_shop(files):
    J = only(files)["jobs"]; put = lambda t, i, v: t[:i] + (v,) + t[i+1:]
    @lru_cache(None)
    def best(done, jr, mr):
        res = None
        for j in range(5):
            if done[j] < 3:
                m, d = J[j][done[j]]; end = max(jr[j], mr[m]) + d
                span, seq = best(put(done, j, done[j] + 1), put(jr, j, end), put(mr, m, end))
                res = min(res or (10**9,), (span, (j,) + seq))
        return res or (max(mr), ())
    span, seq = best((0,)*5, (0,)*5, (0,)*3)
    return f"{span}|{','.join(map(str, seq))}"

# Note 8: backtracking over the exact pair constraints.
@note
def seating(files):
    data = only(files); N = data["names"]
    def fits(c, p):
        a, b, v = c["a"], c["b"], c["value"] if "value" in c else 0
        if a not in p or b not in p: return True
        d = abs(p[a] - p[b])
        return {"distance": d == v, "parity": d % 2 == v, "gap": d >= v, "before": p[a] < p[b]}[c["kind"]]
    def go(p):
        if len(p) == 10: yield ",".join(sorted(p, key=p.get)); return
        for s in set(range(10)) - set(p.values()):
            q = {**p, N[len(p)]: s}
            if all(fits(c, q) for c in data["constraints"]): yield from go(q)
    return next(go({}))

# Note 9: arithmetic decoding with exact fractions.
@note
def arithmetic_press(files):
    data = only(files); x = Fr(int(data["tag_hex"], 16), 2 ** data["denominator_power"]); out = ""
    for _ in range(data["length"]):
        x *= sum(data["weights"]); lo = 0
        for a, w in zip(data["alphabet"], data["weights"]):
            if x < lo + w: out += a; x = (x - lo) / w; break
            lo += w
    assert crc(out) == data["crc32"]
    return out

# Note 10: exact 4-point fits until at least 20 of 25 controls agree.
@note
def homography(files):
    data = only(files); D = [(x, y, Fr(u), Fr(v)) for x, y, u, v in data["control"]]; rnd = random.Random(0)
    def linsolve(M):
        M = [[Fr(a) for a in r] for r in M]
        for c in range(8):
            k = next((r for r in range(c, 8) if M[r][c]), None)
            if k is None: return None
            M[c], M[k] = M[k], M[c]; M[c] = [a / M[c][c] for a in M[c]]
            for r in range(8):
                if r != c: M[r] = [a - M[r][c] * b for a, b in zip(M[r], M[c])]
        return [r[-1] for r in M]
    def ap(h, x, y):
        w = h[6]*x + h[7]*y + 101
        return w and ((h[0]*x + h[1]*y + h[2]) / w, (h[3]*x + h[4]*y + h[5]) / w)
    while True:                                   # RANSAC, but with exact fractions
        eqs = []
        for x, y, u, v in rnd.sample(D, 4):
            eqs += [[x,y,1,0,0,0,-u*x,-u*y,101*u], [0,0,0,x,y,1,-v*x,-v*y,101*v]]
        h = linsolve(eqs)
        if h and sum(ap(h, x, y) == (u, v) for x, y, u, v in D) >= 20: break
    target = tuple(map(Fr, data["photograph"]))
    hit, = [(x, y) for x in range(1, 12) for y in range(1, 12) if ap(h, x, y) == target]
    return "%d,%d" % hit

# Note 11: 3-point quadratic fits, keep the best supported one.
@note
def quadratic_clocks(files):
    data = only(files); ties = defaultdict(set)
    for c, x, y in data["tie_points"]: ties[c].add((x, y))
    def fit(pts):
        best = (0,)
        for (x0,y0), (x1,y1), (x2,y2) in combinations(sorted(pts), 3):
            if len({x0, x1, x2}) < 3: continue
            a = (Fr(y2-y0, x2-x0) - Fr(y1-y0, x1-x0)) / (x2 - x1)
            b = Fr(y1-y0, x1-x0) - a * (x0 + x1)
            if a <= 0 or a.denominator > 1 or b.denominator > 1: continue
            a, b = int(a), int(b); k = y0 - a*x0*x0 - b*x0
            best = max(best, (sum(a*x*x + b*x + k == y for x, y in pts), a, b, k))
        return best[1:]
    out = []
    for c, v in data["targets"]:
        a, b, k = fit(ties[c]); out.append(next(t for t in range(100000) if a*t*t + b*t + k == v))
    return ",".join(map(str, out))

# Note 12: random spanning trees until exactly six constraints disagree.
@note
def stations(files):
    K = only(files)["constraints"]; rnd = random.Random(1); names = {x for k in K for x in k[:2]}
    while True:                                   # random spanning trees until only 6 edges disagree
        ks = rnd.sample(K, len(K)); p = {ks[0][0]: 0}; grew = True
        while grew:
            grew = False
            for a, b, d in ks:
                if a in p and b not in p: p[b] = p[a] + d; grew = True
                elif b in p and a not in p: p[a] = p[b] - d; grew = True
        if len(p) == len(names) and sum(p[b] - p[a] != d for a, b, d in K) == 6:
            return ",".join(sorted(p, key=p.get))

# Note 13: undo each rotation and overlay fragments on the 101-cell ring.
@note
def cyclic_cells(files):
    data = only(files); X = {}
    for start, rot, f in data["records"]:
        for i, v in enumerate(f): assert X.setdefault((start + (i + rot) % 16) % 101, v) == v
    return ",".join(str(X[i]) for i in data["indices"])

# Note 14: the lost shard is parity, so join data lanes 0-5.
@note
def stripes(files):
    lanes = {}
    for f in files.values():
        if "base64" in f:
            b = raw(f); assert crc(b[:-4]) == int.from_bytes(b[-4:], "big"); lanes[b[2]] = b[3:-4]
    return slice256(b"".join(lanes[i] for i in range(6)), files["card.json"]["json"])   # parity lane is the lost one

# Note 15: sort by sequence number and replay.
@note
def replay_journal(files):
    data = only(files); fs = {k: bytes.fromhex(v) for k, v in data["initial"].items()}; snap = {}
    for _, op, name, *a in sorted(data["journal"]):
        if op == "checkpoint": snap[name] = dict(fs)
        elif op == "rollback": fs = dict(snap[name])
        elif op == "rename": fs[a[0]] = fs.pop(name)
        else:
            b = bytearray(fs[name])
            for i, x in enumerate(bytes.fromhex(a[1])): b[a[0] + i] ^= x
            fs[name] = bytes(b)
    return fs[data["target"]].hex()

# Note 16: vote for (source position, mask) of every emitted lane.
@note
def serial_lanes(files):
    card = files["card.json"]["json"]; words = [None] * 8
    cal = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in card["calibration"]]
    for c in range(8):
        _, pos, mask = max((n, p, m) for p in range(8)
                           for m, n in Counter(b[c] ^ a[p] for a, b in cal).items())
        words[pos] = bytes(x ^ mask for x in raw(files[f"lanes/{c}.bin"]))
    return slice256(b"".join(map(bytes, zip(*words))), card)

# Note 17: undo the XOR chain, drop bad CRCs, follow parent links.
@note
def chained_frames(files):
    card = files["card.json"]["json"]; ok = {}
    for f in files.values():
        if "base64" not in f: continue
        b = raw(f); seq, parent, n, want = struct.unpack(">HIHI", b[:12]); prev, out = 0, bytearray()
        for x in b[12:]: prev ^= x ^ ((parent ^ seq * 41) & 255); out.append(prev)
        if len(out) == n and crc(bytes(out)) == want: ok[want] = parent, bytes(out)
    cur, data = card["terminal_crc"], b""
    while cur: cur, part = ok[cur]; data = part + data
    return slice256(data, card)

# Note 18: vote for (multiplier, bias), then undo the feedback.
@note
def affine_feedback(files):
    card = files["card.json"]["json"]; prev = card["initial_feedback"]; out = bytearray()
    _, m, b = max((sum((m*x + b) % 256 == y for x, y in card["calibration"]), m, b)
                  for m in range(1, 256, 2) for b in range(256))
    for y in raw(files["capture.bin"]): out.append((y - b) * pow(m, -1, 256) % 256 ^ prev); prev = y
    return slice256(bytes(out), card)

# Note 19: carve records by marker, check digests, walk back from terminal.
@note
def carve_image(files):
    data = only(files); img = base64.b64decode(data["image"]); ok = {}; i = -1
    while (i := img.find(b"\x9d\x53\x52", i + 1)) >= 0:
        b = img[i+3:]
        if len(b) < 23: continue
        end = 23 + b[22]; body, dig = b[:end], b[end:end+16]
        if hashlib.sha256(body).digest()[:16] == dig and crc(body + dig) == int.from_bytes(b[end+16:end+20], "big"):
            ok[dig] = body[6:22], body[23:]
    cur, out = bytes.fromhex(data["terminal"]), b""
    while any(cur): cur, part = ok[cur]; out = part + out
    return out.decode()

# Note 20: solve six points per stripe for the coefficients mod 257.
@note
def reed_solomon(files):
    data = only(files); P = 257; X = dict(data["lane_calibration"]); S = defaultdict(list)
    for s, lane, v in data["packets"]: S[s].append((X[lane], v))
    def coeffs(pts):
        M = [[pow(x, i, P) for i in range(6)] + [v] for x, v in pts[:6]]
        for c in range(6):
            k = next(r for r in range(c, 6) if M[r][c]); M[c], M[k] = M[k], M[c]
            inv = pow(M[c][c], -1, P); M[c] = [a * inv % P for a in M[c]]
            for r in range(6):
                if r != c: M[r] = [(a - M[r][c] * b) % P for a, b in zip(M[r], M[c])]
        return bytes(r[-1] for r in M)
    return b"".join(coeffs(S[s]) for s in sorted(S)).decode()

# Note 21: try byte candidates by popularity until the CRC matches.
@note
def replicas(files):
    S = defaultdict(list); out = b""
    for s, *r in only(files)["rows"]: S[s].append(r)
    for s in sorted(S):
        key, start, _, want = S[s][0]
        for guess in product(*[[v for v, _ in Counter(col).most_common()] for col in zip(*[r[2] for r in S[s]])]):
            prev, msg = start, bytearray()
            for x in guess: prev ^= x ^ key; msg.append(prev)
            if crc(bytes(msg)) == want: out += msg; break
        else: raise ValueError(s)
    return out.decode()

if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "Quarantine_Ward_Six.sqlite"
    book = json.loads(sqlite3.connect(f"file:{path}?mode=ro", uri=True).execute("select body from sealed_notes").fetchone()[0])
    answer = rebuild(path); print("[+] token  ", answer)
    for n, solver in enumerate(SOLVERS, 1):
        page = json.loads(unseal(book, n, answer))
        t = time.time(); answer = solver({f["name"]: f for f in page["evidence"]})
        for f in page["evidence"]:
            h = (f.get("json") or {}).get("answer_sha256") if isinstance(f.get("json"), dict) else None
            assert h in (None, sha(answer))
        short = answer if len(answer) <= 40 else answer[:37] + "..."
        print(f"[+] note {n:>2}  {solver.__name__:<17} {time.time() - t:5.1f}s  {short}", flush=True)
    print("[+] flag   ", unseal(book, 22, answer).decode())
