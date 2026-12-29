import base64
import hashlib
import hmac
import io
import json
import struct
import sys
import wave
import zlib
from collections import Counter, defaultdict
from itertools import combinations, permutations

import numpy as np

P = 257


def sha(b):
    return hashlib.sha256(b).hexdigest()


def crc_tail_ok(b):
    return zlib.crc32(b[:-4]) == int.from_bytes(b[-4:], "big")


def nibbles_to_bytes(n):
    return bytes(n[i] * 16 + n[i + 1] for i in range(0, len(n) - 1, 2))


def hamming_nibble(word):
    q = list(word)
    s = 0
    for i, bit in enumerate(q):
        if bit:
            s ^= i + 1
    if s:
        q[s - 1] ^= 1
    return q[2] * 8 + q[4] * 4 + q[5] * 2 + q[6]


def solve_mod(A, b, p=P):
    M = [[v % p for v in row] + [r % p] for row, r in zip(A, b)]
    n = len(M)
    for c in range(n):
        piv = next((r for r in range(c, n) if M[r][c]), None)
        if piv is None:
            return None
        M[c], M[piv] = M[piv], M[c]
        inv = pow(M[c][c], -1, p)
        M[c] = [v * inv % p for v in M[c]]
        for r in range(n):
            if r != c and M[r][c]:
                f = M[r][c]
                M[r] = [(u - f * v) % p for u, v in zip(M[r], M[c])]
    return [row[-1] for row in M]


def riff_chunks(data):
    out, p = {}, 12
    while p + 8 <= len(data):
        n = struct.unpack("<I", data[p + 4:p + 8])[0]
        out[data[p:p + 4]] = data[p + 8:p + 8 + n]
        p += 8 + n + (n & 1)
    return out


def template(mode, k, N):
    t = np.arange(N) / N
    s, c, pi = np.sin, np.cos, np.pi
    if mode == "two-tone":
        return (s(2*pi*(3 + k//4)*t) + c(2*pi*(8 + k % 4)*t)) / 2
    if mode == "phase":
        return c(2*pi*5*t + pi*k/8)
    if mode == "chirp":
        return s(2*pi*(2*t + (k + 2)*t*t/2))
    if mode == "position":
        return np.where(np.floor(16*t) == k, 1, -0.15)
    if mode == "amplitude":
        return (k - 7.5)/8 * s(2*pi*4*t)
    if mode == "parallel":
        return sum((1 if k >> j & 1 else -1) * s(2*pi*(j + 2)*t) for j in range(4)) / 4
    raise ValueError(mode)


def audio_token(x, spec):
    h = x[:5] / 100
    token = b""
    for b in spec["bursts"]:
        N = b["symbol_samples"]
        y = x[b["frame_start"]:b["frame_start"] + b["frame_count"]]
        T = [1200 * template(b["mode"], k, N) for k in range(16)]
        prev, ks = np.zeros(4), []
        for q in range(len(y) // N):
            r = y[q*N:(q + 1)*N]
            err = [np.sum((r - np.convolve(np.r_[prev, t], h)[4:4 + N])**2) for t in T]
            k = int(np.argmin(err))
            ks.append(k)
            prev = T[k][-4:]
        known = b["known_prefix"]
        (a, c), = [(a, c) for a in range(1, 16, 2) for c in range(16)
                   if all((a*u + c) % 16 == v for u, v in zip(known, ks))]
        token += nibbles_to_bytes([pow(a, -1, 16) * (k - c) % 16 for k in ks][len(known):])
    return token.hex()


class Notebook:
    def __init__(self, nb):
        self.salt = bytes.fromhex(nb["salt"])
        self.pages = nb["pages"]

    def open(self, n, answer):
        page = self.pages[n - 1]
        body = base64.b64decode(page["body"])
        key = hashlib.sha256(answer.encode() + self.salt).digest()
        ks = b"".join(hmac.new(key, struct.pack(">HI", n, i), hashlib.sha256).digest()
                      for i in range(len(body) // 32 + 1))
        plain = zlib.decompress(bytes(a ^ b for a, b in zip(body, ks)))
        assert sha(plain) == page["sha256"]
        if n == len(self.pages):
            return plain.decode()
        return {e["name"]: e["json"] if "json" in e else base64.b64decode(e["base64"])
                for e in json.loads(plain)["evidence"]}


def only(ev):
    return next(iter(ev.values()))


def note1(ev):
    R = ev["receiver.json"]
    x = np.frombuffer(ev["capture.i16"], "<i2").astype(float)
    p = np.frombuffer(ev["pilot.i16"], "<i2")
    runs = np.diff(np.r_[-1, np.flatnonzero(np.diff(p)), len(p) - 1])
    base = runs.min()
    period = np.flatnonzero(runs > base)[0] + 1
    nbits = len(R["sync"]) + R["payload_bytes"] * 14
    edge = np.r_[0, np.cumsum([base + ((i + 1) % period == 0) for i in range(nbits * 31)])]
    cs = np.r_[0, np.cumsum(x)]
    sync = np.array([1 if c == "1" else -1 for c in R["sync"]])
    cand = []
    for st in range(*R["start_interval"]):
        if st + edge[-1] > len(x):
            break
        chips = (cs[st + edge[1:]] - cs[st + edge[:-1]]).reshape(nbits, 31)
        for code in R["chip_candidates"]:
            d = chips @ np.array(code)
            c = d[:len(sync)] @ sync
            cand.append((abs(c), d * np.sign(c)))
    for _, d in sorted(cand, key=lambda t: -t[0])[:20]:
        bits = (d[len(sync):] > 0).astype(int).reshape(7, -1).T
        o = nibbles_to_bytes([int(hamming_nibble(w)) for w in bits])
        if crc_tail_ok(o):
            return o[:-4].decode()


def note2(ev):
    T = ev["impulse-calibration.json"]["trials"]
    R = ev["shuffled-ring.json"]
    A = np.array([t[0] for t in T], float)
    y = np.array([t[1] for t in T], float) - A[:, 0]
    M = np.c_[A[:, 1:], np.ones(len(A))]
    g = np.random.default_rng(0)
    while True:
        i = g.choice(len(A), 9, False)
        try:
            w = np.round(np.linalg.solve(M[i], y[i]))
        except np.linalg.LinAlgError:
            continue
        if (M @ w == y).sum() == len(A) - 9:
            break
    k, bias, S = [1] + [int(v) for v in w[:8]], int(w[8]), R["samples"]
    for q in range(len(S)):
        h = list(R["history_oldest_first"])
        for v in S[q:] + S[:q]:
            n = v - bias - sum(k[d] * h[-d] for d in range(1, 9))
            if not 0 <= n < 128:
                break
            h.append(n)
        else:
            m = bytes(h[8:])
            if zlib.crc32(m) == R["message_crc32"]:
                return m.decode() + "|" + ",".join(map(str, k + [bias]))


def note3(ev):
    C = ev["terminal-card.json"]

    def load(name):
        with wave.open(io.BytesIO(ev[name])) as w:
            return w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float)

    rate, T = load("training.wav")
    _, X = load("recording.wav")
    al, F = C["alphabet"], np.array(C["nominal_frequency_candidates"])
    N = len(T) // 32
    scale = N / C["nominal_training_samples"]
    W = np.exp(-2j*np.pi*np.outer(F/scale/rate, np.arange(max(len(X), len(T)))))
    book = {}
    for i, s in enumerate(C["training_symbols"]):
        e = abs((W[:, i*N:(i + 1)*N] * T[i*N:(i + 1)*N]).sum(1))
        book[s] = sorted(np.argsort(e)[-2:])
    I = np.array([book[s] for s in al])
    cs = np.c_[np.zeros(len(F)), np.cumsum(W[:, :len(X)] * X, axis=1)]
    count = len(C["sync"]) + C["payload_symbols"] + 7
    best = (0, None)
    for delta in C["actual_duration_delta_candidates"]:
        for short in range(500, 760):
            for first in (0, 1):
                e = np.r_[0, np.cumsum([short + delta*((i + first) % 2) for i in range(count)])]
                if e[-1] > len(X):
                    continue
                st = np.arange(0, min(C["start_interval"][1], len(X) - e[-1]) + 1, 4)[:, None]
                E = abs(cs[:, st + e[None, 1:]] - cs[:, st + e[None, :-1]])
                sc = E[I[:, 0]] + E[I[:, 1]]
                tot = sc.max(0).sum(1)
                j = int(np.argmax(tot))
                if tot[j] > best[0]:
                    best = (tot[j], "".join(al[k] for k in sc[:, j].argmax(0)))
    m = best[1]
    msg, crc = m[len(C["sync"]):-7], 0
    for ch in m[-7:]:
        crc = crc * 32 + al.index(ch)
    assert m.startswith(C["sync"]) and zlib.crc32(msg.encode()) == crc
    return msg + "|" + ",".join("%d/%d" % tuple(F[book[s]]) for s in al)


def note4(ev):
    C, R = ev["codebook-calibration.json"], ev["capture.json"]

    def enc(n):
        a, b, c, d = n >> 3 & 1, n >> 2 & 1, n >> 1 & 1, n & 1
        return [a ^ b ^ d, a ^ c ^ d, a, b ^ c ^ d, b, c, d]

    perm, pol = [], []
    for c in range(7):
        _, k, p = max((sum((enc(n)[k] ^ p) == w[c] for n, w in C["training"]), k, p)
                      for k in range(7) for p in (0, 1))
        perm.append(k)
        pol.append(p)
    W = R["word_count"]
    plane = {t: R["bits"][i*W:(i + 1)*W] for i, t in enumerate(R["planes"])}
    tag = {t["actual_plane"]: t["tag"] for t in C["plane_tags"]}
    nib = []
    for i in range(W):
        q = [0] * 7
        for c in range(7):
            q[perm[c]] = int(plane[tag[c]][i]) ^ pol[c]
        nib.append(hamming_nibble(q))
    o = nibbles_to_bytes(nib)
    assert crc_tail_ok(o)
    return f"{o[:-4].decode()}|{','.join(map(str, perm))}|{''.join(map(str, pol))}"


def note5(ev):
    C = only(ev)
    rows = C["rows"]
    X = np.array([r["features"] for r in rows], float)
    y = np.array([r["output"] for r in rows], float)
    n, g = len(y), np.random.default_rng(1)
    while True:
        for a, b in combinations(range(6), 2):
            M = np.c_[np.ones(n), X, X[:, a] * X[:, b]]
            i = np.argsort(g.random((2000, n)), 1)[:, :8]
            i = i[abs(np.linalg.det(M[i])) > 1e-6]
            w = np.round(np.linalg.solve(M[i], y[i][..., None])[..., 0])
            w = w[abs(w).max(1) <= C["bound"]]
            if not len(w):
                continue
            hit = w @ M.T == y
            k = hit.sum(1).argmax()
            if hit[k].sum() == n - C["corrupt_rows"]:
                bad = sorted(r["id"] for r, ok in zip(rows, hit[k]) if not ok)
                return f"{a},{b}|{','.join(str(int(v)) for v in w[k])}|{','.join(bad)}"


def note6(ev):
    C, R = ev["known-experiments.json"], ev["capture.json"]
    par = [bin(v).count("1") & 1 for v in range(32)]
    pairs = []
    for t in C["training"]:
        h = 0
        for i, b in enumerate(t["input"]):
            x = h << 1 | int(b)
            h = x & 15
            pairs.append((x, t["output"][3*i:3*i + 3]))
    ch = [max((sum(par[x & m] ^ p == int(o[c]) for x, o in pairs), m, p)
              for m in range(1, 32) for p in (0, 1))[1:] for c in range(3)]
    E, tail = R["encoded"], R["tail_bits"]
    n, cost, back = len(E) // 3, {0: 0}, []
    for i in range(n):
        new, src = {}, {}
        for h, c in cost.items():
            for b in (0,) if i >= n - tail else (0, 1):
                x = h << 1 | b
                d = c + sum(par[x & m] ^ p != int(q) for (m, p), q in zip(ch, E[3*i:3*i + 3]))
                if x & 15 not in new or d < new[x & 15]:
                    new[x & 15], src[x & 15] = d, (h, b)
        cost = new
        back.append(src)
    h, bits = 0, []
    for src in reversed(back):
        h, b = src[h]
        bits.append(str(b))
    bits = "".join(reversed(bits))[:n - tail]
    o = bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))
    assert crc_tail_ok(o)
    return f"{o[:-4].decode()}|{','.join(str(m) for m, _ in ch)}|{''.join(str(p) for _, p in ch)}"


def note7(ev):
    C = only(ev)
    S, g = C["probes"], np.random.default_rng(1)
    A, b = [], []
    for o in range(6):
        while True:
            s = [S[i] for i in g.choice(len(S), 7, False)]
            w = solve_mod([x + [1] for x, _ in s], [y[o] for _, y in s])
            if w and sum(sum(u*v for u, v in zip(w, x + [1])) % P == y[o] for x, y in S) >= len(S) - 5:
                break
        A.append(w[:6])
        b.append(w[6])
    o = bytes(v for t in C["target"] for v in solve_mod(A, [u - v for u, v in zip(t, b)]))
    o = o.rstrip(b"\0")
    assert sha(o) == C["answer_sha256"]
    return o.decode()


def note8(ev):
    C, n = only(ev), 17

    def circ(k):
        return [[k[(i - j) % n] for j in range(n)] for i in range(n)]

    votes = Counter(tuple(solve_mod(circ(x), y) or ()) for x, y in C["probes"])
    k = votes.most_common(1)[0][0]
    o = bytes(v for t in C["target"] for v in solve_mod(circ(k), t)).rstrip(b"\0")
    assert sha(o) == C["answer_sha256"]
    return o.decode()


def note9(ev):
    C = only(ev)
    B = [(x[i:i + 7], y[i:i + 7]) for x, y in C["probes"] for i in range(0, len(x), 7)]
    sub, perm = {}, []
    for i in range(7):
        for j in range(7):
            m = {}
            if all(m.setdefault(y[i], x[j]) == x[j] for x, y in B):
                perm.append(j)
                sub.update(m)
    o = ""
    for q in range(0, len(C["target"]), 7):
        u = [""] * 7
        for i, ch in enumerate(C["target"][q:q + 7]):
            u[perm[i]] = sub[ch]
        o += "".join(u)
    o = o[:C["length"]]
    assert sha(o.encode()) == C["answer_sha256"]
    return o


def note10(ev):
    C = only(ev)
    wires = [max((sum((x >> i & 1) ^ p == (y >> o & 1) for x, y in C["probes"]), i, p)
                 for i in range(32) for p in (0, 1))[1:] for o in range(32)]
    o = b"".join(sum(((y >> k & 1) ^ p) << i for k, (i, p) in enumerate(wires)).to_bytes(4, "little")
                 for y in C["target"])
    assert sha(o) == C["answer_sha256"]
    return o.rstrip(b"\0").decode()


def note11(ev):
    C = ev["card.json"]
    T = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in C["calibration"]]
    lanes = [ev[f"lanes/{i}.bin"] for i in range(8)]
    o = bytearray(8 * len(lanes[0]))
    for c, lane in enumerate(lanes):
        _, pos, mask = max((n, i, m) for i in range(8)
                           for m, n in Counter(a[i] ^ b[c] for a, b in T).items())
        for r, v in enumerate(lane):
            o[8*r + pos] = v ^ mask
    o = bytes(o[:C["size"]])
    assert sha(o) == C["archive_sha256"]
    return o[256:304].decode()


def note12(ev):
    C, m = ev["card.json"], {}
    for e in C["examples"]:
        for a, b in zip(e["encoded"], base64.b32encode(bytes.fromhex(e["raw"])).decode()):
            m[a] = b
    good = {r["order"]: r["content"] for r in ev["records.json"]
            if zlib.crc32(r["content"].encode()) == r["crc32"]}
    s = "".join(m[c] for k in sorted(good) for c in good[k])
    o = base64.b32decode(s + "=" * (-len(s) % 8))[:C["size"]]
    assert sha(o) == C["archive_sha256"]
    return o[256:304].decode()


def note13(ev):
    C = only(ev)
    N = C["block_samples"]
    W = np.exp(-2j*np.pi*C["bin"]*np.arange(N)/N)

    def steps(s):
        z = np.array(s, float).reshape(-1, N) @ W
        return np.round(np.angle(z[1:] / z[:-1]) / (np.pi/2)).astype(int) % 4

    m = {int(a): int(b) for a, b in zip(steps(C["pilot"]), C["pilot_text"][1:])}
    d = [m[int(v)] for v in steps(C["target"])]
    o = bytes(d[i]*64 + d[i + 1]*16 + d[i + 2]*4 + d[i + 3] for i in range(0, len(d), 4))
    assert sha(o) == C["answer_sha256"]
    return o.decode()


def note14(ev):
    C = only(ev)
    al = C["alphabet"]
    M = len(C["pilot"]) // len(al)
    u = np.arange(M) / M
    basis = []
    for k in range(-16, 17):
        ph = 2*np.pi*(14*u + k*u*u/2)
        basis.append(np.linalg.qr(np.c_[np.cos(ph), np.sin(ph)])[0])

    def slopes(s):
        X = np.array(s, float).reshape(-1, M)
        return np.array([np.linalg.norm(X @ q, axis=1) for q in basis]).argmax(0)

    m = dict(zip(slopes(C["pilot"]), al))
    o = "".join(m[k] for k in slopes(C["recording"]))
    assert sha(o.encode()) == C["answer_sha256"]
    return o


def note15(ev):
    C, valid = ev["directory-card.json"], defaultdict(dict)
    for name, b in ev.items():
        if not name.endswith(".bin"):
            continue
        for rev in "AB":
            if rev == "A":
                tag, o, n, crc = struct.unpack("<BBHI", b[:8])
            else:
                crc, o, tag, n = struct.unpack(">IBBH", b[:8])
            if n != len(b) - 8 or n % 2:
                continue
            body = bytes(v ^ (tag ^ o*29) & 255 for v in b[8:])
            out, prev = bytearray(), 0
            for i in range(0, n, 2):
                count, v = body[i:i + 2] if rev == "A" else body[i:i + 2][::-1]
                if not count:
                    break
                for _ in range(count):
                    prev ^= v
                    out.append(prev)
            else:
                if zlib.crc32(out) == crc:
                    valid[o, tag][bytes(out)] = crc

    def walk(i, tag, chain):
        if i == C["blocks"]:
            d = b"".join(chain)
            if zlib.crc32(chain[-1]) == C["terminal_crc32"] and sha(d) == C["archive_sha256"]:
                yield d
            return
        for block, crc in valid.get((i % 8, tag), {}).items():
            yield from walk(i + 1, crc & 255, chain + [block])

    return next(walk(0, 0, [])).decode()


def note16(ev):
    C = only(ev)
    B = [int(c) for c in C["transmitted_bits"]]
    n, known = len(B), C["partial_lengths"]
    missing = sorted(k for k, v in known.items() if v is None)
    pos = [i for lane in range(C["lanes"]) for i in range(lane, n, C["lanes"])]
    bursts = [[(s, l) for l in C["burst_lengths"] for s in range(a, b - l + 1)]
              for a, b in C["burst_windows"]]
    streams = []
    for a in bursts[0]:
        for b in bursts[1]:
            t = B[:]
            for s, l in (a, b):
                for i in range(s, s + l):
                    t[i] ^= 1
            o = [0] * n
            for i, p in enumerate(pos):
                o[p] = t[i]
            streams.append((a, b, o))
    for pm in permutations(C["erased_length_multiset"]):
        table, code, last = {}, 0, 0
        for l, ch in sorted((l, ch) for ch, l in {**known, **dict(zip(missing, pm))}.items()):
            code <<= l - last
            last = l
            table[l, code] = ch
            code += 1
        for a, b, o in streams:
            out, l, v = [], 0, 0
            for x in o:
                v, l = v << 1 | x, l + 1
                if (l, v) in table:
                    out.append(table[l, v])
                    l = v = 0
            m = "".join(out)
            if l == 0 and len(m) == C["plaintext_length"] and zlib.crc32(m.encode()) == C["crc32"]:
                return (f"{m}|{a[0]}:{a[1]},{b[0]}:{b[1]}|"
                        + ",".join(f"{c}:{k}" for c, k in zip(missing, pm)))


def note17(ev):
    groups = defaultdict(list)
    for name, b in ev.items():
        if name.endswith(".bin"):
            groups[b[:10]].append((name.split("/")[-1][:-4], b[10], struct.unpack(">20H", b[11:])))
    chunks, bad = {}, []
    for v in groups.values():
        for ex in combinations(range(len(v)), 2):
            r = [s for i, s in enumerate(v) if i not in ex]
            A = [[pow(x, k, P) for k in range(8)] for _, x, _ in r[:8]]

            def fits(c):
                w = solve_mod(A, [y[c] for _, _, y in r[:8]])
                ok = all(sum(w[k] * pow(x, k, P) for k in range(8)) % P == y[c] for _, x, y in r)
                return w if ok else None

            if fits(0) is None:
                continue
            W = [fits(c) for c in range(20)]
            if None not in W:
                break
        bad += [v[i][0] for i in ex]
        f = bytes(W[c][k] for k in range(8) for c in range(20))
        assert crc_tail_ok(f[:6 + f[1]])
        chunks[f[0]] = f[2:2 + f[1]].decode()
    return "".join(chunks[k] for k in sorted(chunks)) + "|" + ",".join(sorted(bad))


def note18(ev):
    C = ev["card.json"]
    w, h = C["width"], C["height"]
    px = ev["film.ppm"][-w*h*3:]
    m = {v: c["nibble"] for c in C["calibration"] for v in c["samples"]}
    nib = []
    for r in range(h):
        row = [m[v] for v in px[r*w*3:(r + 1)*w*3:3]]
        s = C["row_left_shifts"][r] % w
        nib += row[w - s:] + row[:w - s]
    o = nibbles_to_bytes(nib)[:C["size"]]
    assert sha(o) == C["archive_sha256"]
    return o[256:304].decode()


NOTES = [note1, note2, note3, note4, note5, note6, note7, note8, note9,
         note10, note11, note12, note13, note14, note15, note16, note17, note18]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "Joels_Tuning_Fork.wav"
    with open(path, "rb") as f:
        chunks = riff_chunks(f.read())
    spec = json.loads(chunks[b"qCFG"].rstrip(b"\0"))
    x = np.frombuffer(chunks[b"data"], "<i2").astype(float)
    answer = audio_token(x, spec)
    print("[+] audio token:", answer)
    book = Notebook(spec["notebook"])
    for n, fn in enumerate(NOTES, 1):
        answer = fn(book.open(n, answer))
        print(f"[+] note {n:2d}: {answer[:56]}{'...' if len(answer) > 56 else ''}")
    print("[+] flag:", book.open(19, answer))


if __name__ == "__main__":
    main()
