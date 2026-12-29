"""
The Vaccine Courier - solve script

Decodes the five damaged records into a token, then walks the 22-page
notebook. The answer to each page is the key that decrypts the next one.

Dependencies: numpy, sympy
Usage: python3 "The Vaccine Courier.py" The_Vaccine_Courier.dat
"""
import base64
import hashlib
import hmac
import itertools
import json
import random
import struct
import sys
import zlib
from collections import Counter, defaultdict
from fractions import Fraction
from functools import lru_cache

import numpy as np
from sympy import primerange
from sympy.ntheory.modular import crt

random.seed(1)


# ---------------------------------------------------------------- helpers

def parity(x):
    return bin(x).count("1") & 1


def sha256_hex(text):
    return hashlib.sha256(text.encode()).hexdigest()


def join(values):
    return ",".join(map(str, values))


def bits_to_bytes(bits):
    return int(bits, 2).to_bytes(len(bits) // 8, "big")


def evaluate(coeffs, x, p):
    return sum(c * pow(x, i, p) for i, c in enumerate(coeffs)) % p


def solve_mod(rows, n, p):
    """Solve augmented rows mod p. None if inconsistent, free vars = 0."""
    rows = [r[:] for r in rows]
    pivots = []
    i = 0
    for col in range(n):
        q = next((r for r in range(i, len(rows)) if rows[r][col]), None)
        if q is None:
            continue
        rows[i], rows[q] = rows[q], rows[i]
        inv = pow(rows[i][col], -1, p)
        rows[i] = [e * inv % p for e in rows[i]]
        for r in range(len(rows)):
            if r != i and rows[r][col]:
                f = rows[r][col]
                rows[r] = [(a - f * b) % p for a, b in zip(rows[r], rows[i])]
        pivots.append(col)
        i += 1
    if any(r[n] for r in rows[i:]):
        return None
    x = [0] * n
    for k, col in enumerate(pivots):
        x[col] = rows[k][n]
    return x


def solve_square(rows, n, p):
    """Like solve_mod, but only accepts a unique solution of n rows."""
    rows = [r[:] for r in rows]
    for col in range(n):
        q = next((r for r in range(col, n) if rows[r][col]), None)
        if q is None:
            return None
        rows[col], rows[q] = rows[q], rows[col]
        inv = pow(rows[col][col], -1, p)
        rows[col] = [e * inv % p for e in rows[col]]
        for r in range(n):
            if r != col and rows[r][col]:
                f = rows[r][col]
                rows[r] = [(a - f * b) % p
                           for a, b in zip(rows[r], rows[col])]
    return [r[n:] for r in rows]


def berlekamp_welch(xs, ys, k, e, p):
    """Fit k coefficients through points containing up to e errors."""
    rows = [[pow(x, i, p) for i in range(k + e)]
            + [-y * pow(x, i, p) % p for i in range(e)]
            + [y * pow(x, e, p) % p] for x, y in zip(xs, ys)]
    sol = solve_mod(rows, k + 2 * e, p)
    num, loc = sol[:k + e], sol[k + e:] + [1]
    out = [0] * k
    for i in range(k - 1, -1, -1):
        c = out[i] = num[i + e]
        for t in range(e + 1):
            num[i + t] = (num[i + t] - c * loc[t]) % p
    assert not any(num)
    return out


def split_pairs(rows, deg, e, p):
    """Separate two polynomials from unordered value pairs."""
    xs = [r[0] for r in rows]
    s = berlekamp_welch(xs, [(a + b) % p for _, a, b in rows], deg + 1, e, p)
    m = berlekamp_welch(xs, [a * b % p for _, a, b in rows],
                        2 * deg + 1, e, p)
    bad = sorted(x for x, a, b in rows
                 if evaluate(s, x, p) != (a + b) % p
                 or evaluate(m, x, p) != a * b % p)
    # S^2 - 4M = (A - B)^2, so take the polynomial square root
    disc = [-4 * c % p for c in m]
    for i in range(deg + 1):
        for k in range(deg + 1):
            disc[i + k] = (disc[i + k] + s[i] * s[k]) % p
    d = [0] * (deg + 1)
    d[deg] = next(t for t in range(p) if t * t % p == disc[2 * deg])
    inv = pow(2 * d[deg], -1, p)
    for k in range(deg - 1, -1, -1):
        cross = sum(d[a] * d[k + deg - a] for a in range(k + 1, deg))
        d[k] = (disc[k + deg] - cross) * inv % p
    half = pow(2, -1, p)
    first = [(x + y) * half % p for x, y in zip(s, d)]
    second = [(x - y) * half % p for x, y in zip(s, d)]
    return sorted([first, second]), bad


def solve_gf2(rows, n):
    """Rows are ints with the right-hand side stored at bit n."""
    pivots = {}
    for r in rows:
        for b, q in pivots.items():
            if r >> b & 1:
                r ^= q
        low = r & ((1 << n) - 1)
        if not low:
            if r:
                return None
            continue
        b = low.bit_length() - 1
        for k in pivots:
            if pivots[k] >> b & 1:
                pivots[k] ^= r
        pivots[b] = r
    if len(pivots) < n:
        return None
    return sum((pivots[b] >> n & 1) << b for b in range(n))


def hamming74(word):
    """Correct one error, return the nibble (data at 3,5,6,7 MSB first)."""
    word = list(word)
    syndrome = 0
    for i in range(7):
        if word[i]:
            syndrome ^= i + 1
    if syndrome:
        word[syndrome - 1] ^= 1
    return word[2] << 3 | word[4] << 2 | word[5] << 1 | word[6]


# ------------------------------------------------------------ the records

def hamming84(m):
    b = [0] * 9
    for i, pos in enumerate((3, 5, 6, 7)):
        b[pos] = m >> i & 1
    for q in (1, 2, 4):
        b[q] = sum(b[pos] for pos in (3, 5, 6, 7) if pos & q) & 1
    b[8] = sum(b[1:8]) & 1
    return sum(b[i] << (i - 1) for i in range(1, 9))


def reed_muller(m):
    return sum((parity(m & 31 & x) ^ (m >> 5)) << x for x in range(32))


def nearest_codeword(rec, encode):
    k = rec["message_bits"]
    book = [encode(m) for m in range(1 << k)]
    bits, dists = "", []
    for w in rec["words"]:
        d, m = min((bin(w ^ c).count("1"), m) for m, c in enumerate(book))
        dists.append(d)
        bits += format(m, f"0{k}b")
    if rec["padding_bits"]:
        bits = bits[:-rec["padding_bits"]]
    return bits_to_bytes(bits), dists


def viterbi(rec):
    b = rec["bits"]
    states = {0: (0, ())}
    for i in range(0, len(b), 2):
        nxt = {}
        for s, (cost, path) in states.items():
            for u in (0, 1):
                z = s << 1 | u
                cand = (cost + (parity(z & 7) != b[i])
                        + (parity(z & 5) != b[i + 1]), path + (u,))
                if z & 3 not in nxt or cand < nxt[z & 3]:
                    nxt[z & 3] = cand
        states = nxt
    cost, path = states[0]
    return bits_to_bytes("".join(map(str, path[:-2]))), cost


def prime_sampler(rec):
    p, rows, k = rec["p"], rec["rows"], rec["degree_bound"] + 1
    while True:
        sample = random.sample(rows, k)
        sol = solve_square([[pow(x, j, p) for j in range(k)] + [y]
                            for x, y in sample], k, p)
        c = [r[0] for r in sol]
        good = sum(evaluate(c, x, p) == y for x, y in rows)
        if good >= len(rows) - rec["errors"]:
            return bytes(c), good


def recover_token(records):
    def linear(m):
        w = 0
        for i, row in enumerate(records[2]["basis"]):
            if m >> i & 1:
                w ^= row
        return w

    parts = []
    for i, enc in enumerate((hamming84, reed_muller, linear)):
        part, dists = nearest_codeword(records[i], enc)
        print(f"record {i + 1}: {part.hex()} errors per word {dists}")
        parts.append(part)
    part, cost = viterbi(records[3])
    print(f"record 4: {part.hex()} path cost {cost}")
    parts.append(part)
    part, good = prime_sampler(records[4])
    print(f"record 5: {part.hex()} {good}/{len(records[4]['rows'])} agree")
    parts.append(part)
    return b"".join(parts).hex()


# --------------------------------------------------------------- notebook

def open_page(book, n, previous):
    key = hashlib.sha256(previous.encode()
                         + bytes.fromhex(book["salt"])).digest()
    page = book["pages"][n - 1]
    body = base64.b64decode(page["body"])
    stream = b"".join(
        hmac.new(key, n.to_bytes(2, "big") + i.to_bytes(4, "big"),
                 hashlib.sha256).digest()
        for i in range(len(body) // 32 + 1))
    text = zlib.decompress(bytes(a ^ b for a, b in zip(body, stream)))
    assert hashlib.sha256(text).hexdigest() == page["sha256"]
    return text.decode()


# ----------------------------------------------------------- page solvers
# Each takes the page's evidence list and returns the canonical answer.

def page01(ev):
    """Two polynomials mixed in unordered pairs."""
    j = ev[0]["json"]
    rows = [(r["x"], *r["unordered_pair"])
            for r in j["rows"] if r["unordered_pair"]]
    (a, b), bad = split_pairs(rows, j["degree_each"], j["bad_pairs"],
                              j["modulus"])
    print("  bad x:", bad)
    return "|".join(map(join, (a, b, bad)))


def page02(ev):
    """Chain CRC-valid fragments by the low byte of the previous CRC."""
    card, blocks = ev[0]["json"], {}
    for e in ev[1:]:
        raw = base64.b64decode(e["base64"])
        for rev in "AB":
            if rev == "A":
                tag, ordinal, size, crc = struct.unpack("<BBHI", raw[:8])
            else:
                crc, ordinal, tag, size = struct.unpack(">IBBH", raw[:8])
            if size != len(raw) - 8 or size % 2:
                continue
            data = bytes(x ^ ((tag ^ (ordinal * 29)) & 255) for x in raw[8:])
            runs, valid = b"", True
            for i in range(0, size, 2):
                count, value = data[i], data[i + 1]
                if rev == "B":
                    count, value = value, count
                valid &= count != 0
                runs += bytes([value]) * count
            prev, text = 0, bytearray()
            for x in runs:
                prev ^= x
                text.append(prev)
            if valid and zlib.crc32(text) == crc:
                blocks[tag, ordinal, bytes(text)] = crc
    index = defaultdict(list)
    for (tag, ordinal, text), crc in blocks.items():
        index[tag, ordinal].append((text, crc))
    n, last = card["blocks"], card["terminal_crc32"]

    @lru_cache(None)
    def count(i, tag):
        return sum(int(crc == last) if i == n - 1 else count(i + 1, crc & 255)
                   for _, crc in index[tag, i % 8])

    def walk(i, tag, acc):
        for text, crc in index[tag, i % 8]:
            if i == n - 1:
                full = acc + text
                if (crc == last and hashlib.sha256(full).hexdigest()
                        == card["archive_sha256"]):
                    return full
            elif count(i + 1, crc & 255):
                found = walk(i + 1, crc & 255, acc + text)
                if found:
                    return found

    print(f"  {len(ev) - 1} fragments, {len(blocks)} valid blocks,",
          f"{count(0, 0)} possible chains")
    return walk(0, 0, b"").decode()


def page03(ev):
    """Despread the genuine frame from two overlapping ones."""
    files = {e["name"]: e for e in ev}

    def samples(name):
        return np.frombuffer(base64.b64decode(files[name]["base64"]),
                             "<i2").astype(float)

    capture, pilot = samples("capture.i16"), samples("pilot.i16")
    j = files["receiver.json"]["json"]
    words = j["payload_bytes"] * 2
    nbits = len(j["sync"]) + words * 7
    nchips = nbits * 31
    sync = np.array([1 if c == "1" else -1 for c in j["sync"]])
    timing = []
    for base in j["base_candidates"]:
        for period in j["extra_period_candidates"]:
            reps = [base + ((i + 1) % period == 0) for i in range(nchips)]
            chip = np.repeat(np.arange(nchips), reps)
            sign = 1 - 2 * (chip[:len(pilot)] % 2)
            timing.append((int(abs((sign * pilot).sum())), base, period, chip))
    timing.sort(key=lambda t: -t[0])
    print("  timing (score, base, period):", [t[:3] for t in timing[:3]])
    chip = timing[0][3]
    hits = []
    lo, hi = j["start_interval"]
    for start in range(lo, hi + 1):
        if start + len(chip) > len(capture):
            continue
        sums = np.bincount(chip, capture[start:start + len(chip)])
        sums = sums.reshape(nbits, 31)
        for k, code in enumerate(j["chip_candidates"]):
            d = sums @ np.array(code)
            hits.append((int(abs((d[:16] * sync).sum())), start, k, d))
    hits.sort(key=lambda t: -t[0])
    print("  sync (score, start, code):", [h[:3] for h in hits[:3]])
    for _, start, k, d in hits[:10]:
        if (d[:16] * sync).sum() < 0:
            d = -d
        code = (d[16:] > 0).astype(int).reshape(7, words).T
        nib = [hamming74(w) for w in code]
        data = bytes(nib[i] << 4 | nib[i + 1] for i in range(0, words, 2))
        if zlib.crc32(data[:32]).to_bytes(4, "big") == data[32:]:
            print(f"  CRC ok at start {start}, code {k}")
            return data[:32].decode()


def page04(ev):
    """Canonical Huffman with four unknown lengths and two bursts."""
    j = ev[0]["json"]
    sent = [int(c) for c in j["transmitted_bits"]]
    n, lanes = len(sent), j["lanes"]
    missing = sorted(k for k, v in j["partial_lengths"].items() if v is None)
    order = [i for lane in range(lanes) for i in range(lane, n, lanes)]
    windows = [[(s, size) for size in j["burst_lengths"]
                for s in range(a, b - size + 1)]
               for a, b in j["burst_windows"]]
    found, tried = set(), 0
    for perm in set(itertools.permutations(j["erased_length_multiset"])):
        lengths = dict(j["partial_lengths"])
        lengths.update(zip(missing, perm))
        table, code, prev = {}, 0, 0
        for size, ch in sorted((v, k) for k, v in lengths.items()):
            code <<= size - prev
            prev = size
            table[size, code] = ch
            code += 1
        for bursts in itertools.product(*windows):
            tried += 1
            fixed = sent[:]
            for s, size in bursts:
                for i in range(s, s + size):
                    fixed[i] ^= 1
            bits = [0] * n
            for i, o in enumerate(order):
                bits[o] = fixed[i]
            text, v, size = "", 0, 0
            for x in bits:
                v = v * 2 + x
                size += 1
                if (size, v) in table:
                    text += table[size, v]
                    v = size = 0
                elif size > 8:
                    break
            if (size == 0 and len(text) == j["plaintext_length"]
                    and zlib.crc32(text.encode()) == j["crc32"]):
                found.add("|".join((
                    text, ",".join("%d:%d" % b for b in bursts),
                    ",".join(f"{m}:{lengths[m]}" for m in missing))))
    assert len(found) == 1
    answer = found.pop()
    print(f"  {tried} combinations, 1 match:", answer.split("|", 1)[1])
    return answer


def page05(ev):
    """Permuted affine cipher over F31 with feedback."""
    j, cap = ev[0]["json"], ev[1]["json"]
    p = j["modulus"]
    votes = Counter(tuple(r["canonical"].index(v) for v in r["exported"])
                    for r in j["channel_labels"]
                    if sorted(r["canonical"]) == sorted(r["exported"]))
    perm = votes.most_common(1)[0][0]
    print("  bus order", perm, "votes", votes.most_common(1)[0][1])

    def unpermute(row):
        c = [0] * 6
        for i, k in enumerate(perm):
            c[k] = row[i]
        return c

    data = [(s["id"], s["stimulus"], unpermute(s["exported"]))
            for s in j["samples"]]
    while True:
        a = solve_square([x + [1] + y for _, x, y in random.sample(data, 7)],
                         7, p)
        if not a:
            continue
        bad = [i for i, x, y in data
               if [sum(v * a[r][k] for r, v in enumerate(x + [1])) % p
                   for k in range(6)] != y]
        if len(bad) <= j["sample_faults"]:
            break
    print("  bad samples:", sorted(bad))
    prev, text = cap["initial_feedback"], ""
    for block in cap["blocks"]:
        y = unpermute(block)
        x = solve_square([[a[i][k] for i in range(6)]
                          + [(y[k] - a[6][k]) % p] for k in range(6)], 6, p)
        text += "".join(cap["alphabet"][(v[0] - q) % p]
                        for v, q in zip(x, prev))
        prev = y
    assert zlib.crc32(text.encode()) == cap["crc32"]
    return text + "|" + ",".join(sorted(bad))


def page06(ev):
    """Noisy 20-bit GF(2) map, solved with a Walsh-Hadamard transform."""
    j = ev[0]["json"]
    w, traces = j["width"], j["traces"]
    masks, best, second = [], [], []
    for k in range(w):
        a = np.zeros(1 << w, np.int32)
        for x, y in traces:
            a[x] += 1 - 2 * (y >> k & 1)
        for i in range(w):
            a = a.reshape(-1, 2, 1 << i)
            a = np.concatenate([a[:, :1] + a[:, 1:], a[:, :1] - a[:, 1:]], 1)
        a = a.ravel()
        top = np.argsort(-abs(a))[:2]
        masks.append((int(top[0]), int(a[top[0]] < 0)))
        errors = (len(traces) - abs(a[top])) // 2
        best.append(int(errors[0]))
        second.append(int(errors[1]))
    print(f"  errors of best mask {min(best)}-{max(best)},",
          f"of runner-up {min(second)}-{max(second)}")
    out = [solve_gf2([m | ((y >> k & 1) ^ c) << w
                      for k, (m, c) in enumerate(masks)], w)
           for y in j["capture"]]
    return ",".join("%05x" % v for v in out)


def page07(ev):
    """Page 1 again, with the prime and the x labels hidden."""
    j, mirror = ev[0]["json"], ev[1]["json"]
    tests = j["register_tests"]

    def agree(q):
        return sum((a * b + c - r) % q == 0 for a, b, c, r in tests)

    p = max(primerange(*j["prime_interval"]), key=agree)
    tags, best = j["tag_calibration"], (0,)
    for (x1, t1), (x2, t2) in itertools.combinations(tags, 2):
        gain = (t1 - t2) * pow(x1 - x2, -1, p) % p
        bias = (t1 - gain * x1) % p
        good = sum((gain * x + bias - t) % p == 0 for x, t in tags)
        best = max(best, (good, gain, bias))
    good, gain, bias = best
    print(f"  p={p} ({agree(p)}/{len(tests)}), gain={gain}, bias={bias}",
          f"({good}/{len(tags)})")
    inv = pow(gain, -1, p)
    rows = [((r["tag"] - bias) * inv % p, *r["pair"]) for r in mirror["rows"]]
    (a, b), bad = split_pairs(rows, mirror["degree"],
                              mirror["corrupted_pairs"], p)
    print("  bad x:", bad)
    return f"{p},{gain},{bias}|" + "|".join(map(join, (a, b, bad)))


def page08(ev):
    """Phase synchronisation: spectral start, then neighbour voting."""
    j = ev[0]["json"]
    p, nodes = j["modulus"], j["nodes"]
    pos, n = {name: i for i, name in enumerate(nodes)}, len(nodes)
    edges = [(r["id"], pos[r["a"]], pos[r["b"]], r["delta"])
             for r in j["readings"]]
    adj = [[] for _ in nodes]
    for _, a, b, d in edges:
        adj[b].append((a, d))
        adj[a].append((b, -d))
    rng = np.random.default_rng(0)

    def score(x):
        return sum((x[b] - x[a] - d) % p == 0 for _, a, b, d in edges)

    h = np.zeros((n, n), complex)
    for _, a, b, d in edges:
        h[b, a] = np.exp(2j * np.pi * d / p)
        h[a, b] = h[b, a].conj()
    v = np.linalg.eigh(h)[1][:, -1]
    x = [int(round(t)) % p for t in np.angle(v / v[0]) * p / 2 / np.pi]
    now = score(x)
    print(f"  eigenvector alone: {now}/{len(edges)} readings agree")
    while True:
        for i in rng.permutation(n):
            x[i] = Counter((x[a] + d) % p
                           for a, d in adj[i]).most_common(1)[0][0]
        new = score(x)
        if new <= now:
            break
        now = new
    name, phase = j["anchor"]
    shift = (phase - x[pos[name]]) % p
    x = [(t + shift) % p for t in x]
    bad = sorted(i for i, a, b, d in edges if (x[b] - x[a] - d) % p)
    print(f"  after voting: {score(x)} agree, {len(bad)} altered")
    assert len(bad) == j["faults"]
    return join(x) + "|" + ",".join(bad)


def page09(ev):
    """Infer a prefix-free dictionary by constraint propagation."""
    j, target = ev[0]["json"], ev[1]["json"]
    cand = {}

    def clash(u, v):
        return u.startswith(v) or v.startswith(u)

    def splits(gloss, enc):
        out = []
        for a, b in itertools.product((2, 3, 4), repeat=2):
            if not 2 <= len(enc) - a - b <= 4:
                continue
            w = (enc[:a], enc[a:a + b], enc[a + b:])
            if (all(k not in cand or x in cand[k] for k, x in zip(gloss, w))
                    and all(w[i] == w[k] if gloss[i] == gloss[k]
                            else not clash(w[i], w[k])
                            for i in range(3) for k in range(i))):
                out.append(w)
        return out

    changed = True
    while changed:
        changed = False
        for ex in j["examples"]:
            options = splits(ex["gloss"], ex["encoded"])
            for i, k in enumerate(ex["gloss"]):
                s = {w[i] for w in options}
                if k in cand:
                    s &= cand[k]
                if cand.get(k) != s:
                    cand[k] = s
                    changed = True
        for k in cand:
            if len(cand[k]) == 1:
                v = next(iter(cand[k]))
                for q in cand:
                    keep = {u for u in cand[q] if q == k or not clash(u, v)}
                    if keep != cand[q]:
                        cand[q] = keep
                        changed = True
    assert all(len(v) == 1 for v in cand.values())
    lexeme = {k: next(iter(v)) for k, v in cand.items()}
    symbol = {v: k for k, v in lexeme.items()}
    text = buf = ""
    for c in target["encoded"]:
        buf += c
        if buf in symbol:
            text += symbol[buf]
            buf = ""
    print(f"  {len(lexeme)} symbols fixed, {len(text)} symbols decoded")
    assert len(text) == target["symbol_count"] and not buf
    assert zlib.crc32(text.encode()) == target["crc32"]
    return text + "|" + ",".join(lexeme[c] for c in j["symbols"])


def page10(ev):
    """Postfix calculator with six unnamed operators."""
    j = ev[0]["json"]
    ops = dict(
        ADD=lambda a, b: (a + b) & 255,
        SUB=lambda a, b: (a - b) & 255,
        MUL=lambda a, b: a * b & 255,
        XOR=lambda a, b: a ^ b,
        ROL=lambda a, b: (a << (b & 7) | a >> (8 - (b & 7))) & 255,
        MIX=lambda a, b: (3 * a + 5 * b) & 255)

    def run(expr, names):
        stack = []
        for t in expr:
            if isinstance(t, int):
                stack.append(t)
            else:
                b, a = stack.pop(), stack.pop()
                stack.append(ops[names[t]](a, b))
        return stack[0]

    ranked = []
    for perm in itertools.permutations(ops):
        names = dict(zip(j["operators"], perm))
        misses = sum(run(c["expression"], names) != c["result"]
                     for c in j["calibration"])
        ranked.append((misses, names))
    ranked.sort(key=lambda t: t[0])
    names = ranked[0][1]
    print("  best mapping misses", ranked[0][0], "next best", ranked[1][0])
    text = "".join(chr(run(e, names)) for e in j["program"])
    assert zlib.crc32(text.encode()) == j["crc32"]
    tags = ",".join(f"{k}:{names[k]}" for k in sorted(names))
    print("  " + tags)
    return text + "|" + tags


def page11(ev):
    """Affine map over F257 with single bad cells."""
    j = ev[0]["json"]
    p, probes, n, rows, scores = j["p"], j["probes"], 6, [], []
    for k in range(n):
        best = (0,)
        for _ in range(300):
            c = solve_mod([x + [1, y[k]] for x, y in random.sample(probes, 7)],
                          7, p)
            if c:
                good = sum(sum(a * v for a, v in zip(c, x + [1])) % p == y[k]
                           for x, y in probes)
                best = max(best, (good, c))
        scores.append(best[0])
        rows.append(best[1])
    print(f"  agreement per output cell {scores} of {len(probes)}")
    out = []
    for t in j["target"]:
        out += solve_mod([a[:6] + [(v - a[6]) % p] for a, v in zip(rows, t)],
                         n, p)
    while out[-1] == 0:
        out.pop()
    text = bytes(out).decode()
    assert sha256_hex(text) == j["answer_sha256"]
    return text


def page12(ev):
    """Secret exponents: full discrete log table base 3 mod 65537."""
    j = ev[0]["json"]
    p, log, v = j["p"], {}, 1
    for i in range(p - 1):
        log[v] = i
        v = v * 3 % p
    exps = [log[c] for _, c in j["calibration"]]
    print("  exponents:", exps)
    text = "".join(chr(pow(t, pow(exps[i % 8], -1, p - 1), p))
                   for i, t in enumerate(j["target"]))
    assert sha256_hex(text) == j["answer_sha256"]
    return text


def page13(ev):
    """Pick the right quadratic root for each prime, then CRT."""
    j = ev[0]["json"]
    primes, residues = [], []
    for p, s, q, a, b, tag2, tag3 in j["rows"]:
        roots = [v for v in range(p) if (v * v - s * v + q) % p == 0]
        good = [v for v in roots if (a * v * v + b * v - tag2) % p == 0
                and (v ** 3 + 3 * v + 5 - tag3) % p == 0]
        primes.append(p)
        residues.append(good or roots)
    print("  roots left per prime:", [len(r) for r in residues])
    for combo in itertools.product(*residues):
        text = str(crt(primes, combo)[0])
        if sha256_hex(text) == j["answer_sha256"]:
            return text


def page14(ev):
    """Fractional-linear map over F257 with false entries."""
    j = ev[0]["json"]
    p, probes = j["p"], j["probes"]      # the value p stands for infinity

    def row(x, y):
        if x != p:
            return [0, 0, x, 1] if y == p else [x, 1, -y * x % p, -y % p]
        return [0, 0, 1, 0] if y == p else [1, 0, -y % p, 0]

    def kernel(m):
        m, pivots, i = [r[:] for r in m], [], 0
        for col in range(4):
            q = next((r for r in range(i, len(m)) if m[r][col] % p), None)
            if q is None:
                continue
            m[i], m[q] = m[q], m[i]
            inv = pow(m[i][col], -1, p)
            m[i] = [e * inv % p for e in m[i]]
            for r in range(len(m)):
                if r != i:
                    f = m[r][col]
                    m[r] = [(a - f * b) % p for a, b in zip(m[r], m[i])]
            pivots.append(col)
            i += 1
        if len(pivots) != 3:
            return None
        free = ({0, 1, 2, 3} - set(pivots)).pop()
        x = [0] * 4
        x[free] = 1
        for k, col in enumerate(pivots):
            x[col] = -m[k][free] % p
        return x

    def apply(m, x):
        a, b, c, d = m
        num, den = (a, c) if x == p else ((a * x + b) % p, (c * x + d) % p)
        return p if den == 0 else num * pow(den, -1, p) % p

    best = (0,)
    for _ in range(3000):
        m = kernel([row(x, y) for x, y in random.sample(probes, 3)])
        if m and (m[0] * m[3] - m[1] * m[2]) % p:
            best = max(best, (sum(apply(m, x) == y for x, y in probes), m))
    print(f"  (a,b,c,d) = {tuple(best[1])}, {best[0]}/{len(probes)} agree")
    inverse = {apply(best[1], x): x for x in range(p + 1)}
    text = "".join(chr(inverse[t]) for t in j["target"])
    assert sha256_hex(text) == j["answer_sha256"]
    return text


def page15(ev):
    """Roots of a degree-nine polynomial by trying the whole field."""
    j = ev[0]["json"]
    p = j["p"]
    x = np.arange(p, dtype=np.int64)
    v = np.zeros_like(x)
    for c in j["coefficients"][::-1]:
        v = (v * x + c) % p
    text = join(np.nonzero(v == 0)[0])
    print("  roots:", text)
    assert sha256_hex(text) == j["answer_sha256"]
    return text


def page16(ev):
    """Rebuild a lost shard from XOR parity."""
    card, lanes = ev[0]["json"], {}
    for e in ev[1:]:
        raw = base64.b64decode(e["base64"])
        if zlib.crc32(raw[:-4]).to_bytes(4, "big") == raw[-4:]:
            lanes[int.from_bytes(raw[:2], "big"), raw[2]] = raw[3:-4]
    out = b""
    for stripe in range(card["stripes"]):
        for lane in range(card["data_lanes"]):
            if (stripe, lane) not in lanes:
                print(f"  stripe {stripe}: rebuilding lane {lane}")
                block = bytes(card["block_bytes"])
                for k in range(card["data_lanes"] + 1):
                    if k != lane:
                        block = bytes(a ^ b for a, b in
                                      zip(block, lanes[stripe, k]))
                lanes[stripe, lane] = block
            out += lanes[stripe, lane]
    out = out[:card["size"]]
    assert hashlib.sha256(out).hexdigest() == card["archive_sha256"]
    return out[256:304].decode()


def page17(ev):
    """Noisy affine GF(2) map on 32-bit words."""
    j, n = ev[0]["json"], 32
    probes, masks, scores = j["probes"], [], []
    for k in range(n):
        data = [(x | 1 << n, y >> k & 1) for x, y in probes]
        best = (-1, 0)
        for _ in range(2000):
            m = solve_gf2([x | b << (n + 1)
                           for x, b in random.sample(data, n + 6)], n + 1)
            if m is None:
                continue
            best = max(best, (sum(parity(x & m) == b for x, b in data), m))
            if best[0] >= 0.9 * len(data):
                break
        scores.append(best[0])
        masks.append(best[1])
    print(f"  bit agreement {min(scores)}-{max(scores)} of {len(probes)},",
          f"{sum(len(probes) - s for s in scores)} false bits")
    out = b""
    for t in j["target"]:
        rows = [(m & (1 << n) - 1) | ((t >> k ^ m >> n) & 1) << n
                for k, m in enumerate(masks)]
        out += solve_gf2(rows, n).to_bytes(4, "little")
    text = out.rstrip(b"\0").decode()
    assert sha256_hex(text) == j["answer_sha256"]
    return text


def page18(ev):
    """Bit permutation plus XOR mask over Hamming(7,4)."""
    j = ev[0]["json"]
    probes = j["probes"]
    wiring = [max((sum((x >> i & 1) ^ c == (y >> k & 1) for x, y in probes),
                   i, c) for i in range(8) for c in (0, 1))
              for k in range(8)]
    print("  physical bit <- logical bit:", [i for _, i, _ in wiring],
          "mask 0x%02x" % sum(c << k for k, (_, _, c) in enumerate(wiring)))
    nib = []
    for y in j["channel"]:
        word = sum(((y >> k & 1) ^ c) << i
                   for k, (_, i, c) in enumerate(wiring))
        nib.append(hamming74([word >> i & 1 for i in range(7)]))
    text = bytes(nib[i] << 4 | nib[i + 1]
                 for i in range(0, len(nib), 2)).decode()
    assert sha256_hex(text) == j["answer_sha256"]
    return text


def page19(ev):
    """Homography from control points with false rows, exact fractions."""
    j = ev[0]["json"]
    pts = sorted({(x, y, Fraction(u), Fraction(v))
                  for x, y, u, v in j["control"]})

    def solve(m):
        n, m = len(m), [list(map(Fraction, r)) for r in m]
        for c in range(n):
            q = next((r for r in range(c, n) if m[r][c]), None)
            if q is None:
                return None
            m[c], m[q] = m[q], m[c]
            m[c] = [e / m[c][c] for e in m[c]]
            for r in range(n):
                if r != c and m[r][c]:
                    f = m[r][c]
                    m[r] = [a - f * b for a, b in zip(m[r], m[c])]
        return [r[n] for r in m]

    # u = (ax+by+c)/(gx+hy+101), v = (dx+ey+f)/(gx+hy+101)
    def fit(sample):
        rows = []
        for x, y, u, v in sample:
            rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y, 101 * u])
            rows.append([0, 0, 0, x, y, 1, -v * x, -v * y, 101 * v])
        return solve(rows)

    def inliers(m):
        a, b, c, d, e, f, g, h = m
        good = 0
        for x, y, u, v in pts:
            w = g * x + h * y + 101
            good += (w != 0 and a * x + b * y + c == u * w
                     and d * x + e * y + f == v * w)
        return good

    for sample in itertools.combinations(pts, 4):
        m = fit(sample)
        if m and inliers(m) >= len(pts) - 5:
            break
    a, b, c, d, e, f, g, h = m
    print(f"  a..h = {join(m)}, {inliers(m)}/{len(pts)} distinct points fit")
    u, v = map(Fraction, j["photograph"])
    x, y = solve([[a - u * g, b - u * h, 101 * u - c],
                  [d - v * g, e - v * h, 101 * v - f]])
    text = f"{x},{y}"
    print("  photo at", text)
    assert sha256_hex(text) == j["answer_sha256"]
    return text


def page20(ev):
    """Undo the integer updates in reverse order."""
    j = ev[0]["json"]
    cells = list(map(int, j["terminal"]))
    for i, k, c in j["operations"][::-1]:
        cells[i] -= c * cells[k] ** 2
    text = join(cells)
    print("  initial cells:", text)
    assert sha256_hex(text) == j["answer_sha256"]
    return text


def page21(ev):
    """Interpolate degree-five polynomials from surviving lanes."""
    j = ev[0]["json"]
    p, lane_x, stripes = j["p"], dict(j["lane_calibration"]), {}
    for stripe, lane, value in j["packets"]:
        stripes.setdefault(stripe, []).append(
            [pow(lane_x[lane], i, p) for i in range(6)] + [value])
    text = "".join(chr(c) for s in sorted(stripes)
                   for c in solve_mod(stripes[s], 6, p))
    print(f"  {len(stripes)} stripes, {len(stripes[0])} lanes left in each")
    assert sha256_hex(text) == j["answer_sha256"]
    return text


SOLVERS = [page01, page02, page03, page04, page05, page06, page07,
           page08, page09, page10, page11, page12, page13, page14,
           page15, page16, page17, page18, page19, page20, page21]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "The_Vaccine_Courier.dat"
    with open(path, "rb") as fh:
        dispatch = json.loads(fh.read()[8:])     # skip the 8-byte header
    answer = recover_token(dispatch["records"])
    print("token:", answer)
    book = dispatch["notebook"]
    for n, solver in enumerate(SOLVERS, 1):
        page = json.loads(open_page(book, n, answer))
        print(f"page {n:02d}: {solver.__doc__}")
        answer = solver(page["evidence"])
        shown = answer if len(answer) <= 60 else answer[:57] + "..."
        print("  answer:", shown)
    print("FLAG:", open_page(book, len(book["pages"]), answer))


if __name__ == "__main__":
    main()
