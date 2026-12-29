import bisect
import collections
import hashlib
import itertools
import struct
import sys
import zipfile

NVAR = 8192
MASK = (1 << NVAR) - 1
BASE = 0x3000


def rol(x, k=1):
    return ((x << k) | (x >> (8 - k))) & 255


def crc16(data):
    c = 0xFFFF
    for x in data:
        c ^= x << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021 if c & 0x8000 else c << 1) & 0xFFFF
    return c


def crc8(data):
    c = 0xA5
    for x in data:
        c ^= x
        for _ in range(8):
            c = ((c << 1) ^ 7 if c & 0x80 else c << 1) & 0xFF
    return c


def rom_candidates(raw, continuity, probes):
    known = {"A": {}, "D": {}}
    for line in continuity.split()[1:]:
        group, logical, reader = line.split(",")
        if reader != "?":
            known[group][int(logical)] = int(reader)
    probes = [tuple(int(v, 16) for v in l.split(",")) for l in probes.split()[1:]]

    def fill(have, n):
        lo = [i for i in range(n) if i not in have]
        hi = [i for i in range(n) if i not in have.values()]
        for p in itertools.permutations(hi):
            yield {**have, **dict(zip(lo, p))}

    data_maps = list(fill(known["D"], 8))

    def addr(x, a):
        return sum((x >> i & 1) << a[i] for i in range(15))

    def data(v, d):
        return sum((v >> d[i] & 1) << i for i in range(8))

    for a in fill(known["A"], 15):
        got = [raw[addr(x, a)] for x, _ in probes]
        if any(bin(g).count("1") != bin(y).count("1") for g, (_, y) in zip(got, probes)):
            continue
        for d in data_maps:
            if all(data(g, d) == y for g, (_, y) in zip(got, probes)):
                lut = [data(v, d) for v in range(256)]
                yield a, bytes(lut[raw[addr(x, a)]] for x in range(32768))


def load_vcd(text):
    ch = {"a": [], "b": [], "c": []}
    t = None
    for line in text.split("\n"):
        line = line.strip()
        if line.startswith("#"):
            t = int(line[1:])
        elif t is not None and line and line[0] in "01":
            ch[line[1]].append((t, int(line[0])))
    return ch


def uart_frames(events, bit):
    ts = [t for t, _ in events]
    vs = [v ^ 1 for _, v in events]
    frames, first, i = [], None, 1
    while i < len(ts):
        if vs[i]:
            i += 1
            continue
        start, best = ts[i], None
        for q in range(-30, 31):
            b = bit * (1 + q / 1000)
            err, n, j = 0, 0, i + 1
            while j < len(ts) and ts[j] < start + 10.4 * b:
                k = (ts[j] - start) / b
                err += abs(k - round(k))
                n += 1
                j += 1
            score = err / max(n, 1) + abs(q) * 1e-5
            if best is None or score < best[0]:
                best = (score, b)
        b = best[1]
        bits = [vs[bisect.bisect_right(ts, start + (k + .5) * b) - 1] for k in range(11)]
        value = sum(x << k for k, x in enumerate(bits[1:9]))
        if bits[9]:
            frames.append([value])
        elif frames:
            frames[-1].append(value)
        bit = .8 * bit + .2 * b
        first = first or bit
        while i < len(ts) and ts[i] < start + 10.4 * b:
            i += 1
    return frames, first, bit


def i2c_keys(sda, scl, invert):
    # SCL sorts before SDA on equal timestamps: the slave moves SDA on the falling edge.
    ev = sorted([(t, 1, v ^ invert) for t, v in sda] + [(t, 0, v) for t, v in scl])
    d = c = 1
    bits, keys = [], []
    for t, is_sda, v in ev:
        if t == 0:
            continue
        if is_sda:
            if v != d and c:
                bits = []
            d = v
        else:
            if v and not c:
                bits.append(d)
                if len(bits) == 9:
                    if bits[8]:
                        keys.append(sum(x << (7 - i) for i, x in enumerate(bits[:8])))
                    bits = []
            c = v
    return keys


def word(rom, a):
    return rom[a] | rom[a + 1] << 8


def equations(rom, captures):
    pairs = [(word(rom, 0x2200 + 4 * i), word(rom, 0x2202 + 4 * i)) for i in range(6)]
    alias = {a: p for p in pairs for a in p}

    def var(a):
        return [1 << ((a - BASE) * 8 + b) for b in range(8)]

    def rot(v, k):
        return [v[(b - k) % 8] for b in range(8)]

    rows = []
    for mode, (keys, frames) in enumerate(captures):
        hidden = [word(rom, 0x2240 + 6 * mode + 2 * i) for i in range(3)]
        table = 0x2000 + 0x90 * mode
        for i, body in frames.items():
            for out in range(8):
                acc = [0] * 8
                for k in range(3):
                    p = table + 18 * out + 6 * k
                    mul, add, kx, ky, off, r = rom[p:p + 6]
                    x = ((mul * i + add) & 255) ^ keys[kx]
                    a = BASE + 8 * ((x + rol(keys[ky], 4)) & 0x7F) + off
                    if a in hidden:
                        continue
                    if a in alias:
                        lo, hi = alias[a]
                        v = [m ^ n for m, n in zip(var(lo), rot(var(hi), 1))]
                    else:
                        v = var(a)
                    acc = [m ^ n for m, n in zip(acc, rot(v, (r + i) & 7))]
                rows += [acc[b] | (body[out] >> b & 1) << NVAR for b in range(8)]
    return rows, pairs


def eliminate(rows):
    pivots, bad = {}, 0
    for m in rows:
        while m & MASK:
            h = (m & MASK).bit_length() - 1
            if h not in pivots:
                pivots[h] = m
                break
            m ^= pivots[h]
        else:
            bad += m >> NVAR
    return pivots, bad


def back_substitute(pivots, pairs):
    val, dep = {}, {}
    for h in sorted(pivots):
        v, d, r = pivots[h] >> NVAR & 1, 0, pivots[h] & ((1 << h) - 1)
        while r:
            b = r.bit_length() - 1
            r ^= 1 << b
            if b in pivots:
                v ^= val[b]
                d ^= dep[b]
            else:
                d ^= 1 << b
        val[h], dep[h] = v, d
    ram = [None] * 1024
    for a in range(1024):
        if all(dep.get(a * 8 + b) == 0 for b in range(8)):
            ram[a] = sum(val[a * 8 + b] << b for b in range(8))
    merged = []
    for lo, hi in pairs:
        x = 0
        for b in range(8):
            i, j = (lo - BASE) * 8 + b, (hi - BASE) * 8 + (b - 1) % 8
            h, l = max(i, j), min(i, j)
            assert dep[h] == 1 << l
            x |= val[h] << b
        merged.append(x)
    return ram, merged


class Decoder:
    def __init__(self, rom):
        self.perm = rom[0x16A0:0x16B0]
        self.inv = {v: i for i, v in enumerate(rom[0x1700:0x1800])}

    def record(self, ram, serial):
        slot = (serial * 0x1D + 0x13) & 63
        return [ram[slot * 16 + p] for p in self.perm]

    def adc(self, r, prev):
        out = []
        for ch in range(4):
            k = 0x11 * ch
            lo = (self.inv[r[4 + 2 * ch]] - k - r[1]) & 255
            carry = ((lo + r[1]) & 255) + k > 255
            hi = ((self.inv[r[5 + 2 * ch]] - k - carry) & 255) ^ r[2] ^ r[4 + 2 * ch]
            out.append((prev[ch] + (lo | hi << 8)) & 0xFFFF)
        return out

    @staticmethod
    def valid(r, adc):
        return crc8(r[1:4] + list(struct.pack("<4H", *adc)) + r[12:14] + r[15:]) == r[14]

    def group(self, ram, first, n=8):
        prev, out = [0] * 4, []
        for j in range(n):
            serial = (first + j) & 0xFFFF
            r = self.record(ram, serial)
            if None in r or r[0] != 0x5C or r[1] | r[2] << 8 != serial:
                return None
            prev = self.adc(r, prev)
            if not self.valid(r, prev):
                return None
            out.append((serial, prev, r[12] | r[13] << 8, r[15]))
        return out


def split_pairs(dec, ram, pairs, merged, d2):
    ram = ram[:]
    for i in range(1024):
        if ram[i] is None and i % 16 == dec.perm[0]:
            ram[i] = 0x5C
    slots = [(65535, 0), (7, 2), (15, 4)]
    options = []
    for serial, p in slots:
        prev = dec.group(ram, serial - 7, 7)[-1][1]
        found = []
        for x, y in itertools.product(range(256), repeat=2):
            trial, words = ram[:], []
            for q, a in ((p, x), (p + 1, y)):
                b = rol(a ^ merged[q], 7)
                trial[pairs[q][0] - BASE], trial[pairs[q][1] - BASE] = a, b
                words.append(a | b << 8)
            r = dec.record(trial, serial)
            if dec.valid(r, dec.adc(r, prev)):
                found.append(words)
        options.append(found)

    def leak(a, b, c, d):
        s = a + b
        t = c + d + (s >> 16)
        return ((s & 255) ^ rol(s >> 8 & 255),
                0x20 * (t >> 16) + 0x10 * (s >> 16) + ((t ^ t >> 8) & 15))

    want = [tuple(d2[3 + 2 * i:5 + 2 * i]) for i in range(3)]
    hits = [a + b + c for a in options[0] for b in options[1]
            if leak(a[0], b[1], a[1], b[0]) == want[0]
            for c in options[2]
            if leak(b[0], c[1], b[1], c[0]) == want[1]
            and leak(c[0], a[1], c[1], a[0]) == want[2]]
    print("pair options", [len(o) for o in options], "-> solutions", len(hits))
    assert len(hits) == 1
    for (lo, hi), w in zip(pairs, hits[0]):
        ram[lo - BASE], ram[hi - BASE] = w & 255, w >> 8
    return ram


def main(path):
    z = zipfile.ZipFile(path)
    text = lambda n: z.read(n).decode()

    captures, d2, dropped = [], None, []
    layout = [("scope-1.vcd", "a", "c", "b", 1, 4880, 0x73),
              ("scope-2.vcd", "b", "a", "c", 0, 2430, 0xB6)]
    for name, tx, sda, scl, inv, bit, kind in layout:
        ch = load_vcd(text(name))
        keys = i2c_keys(ch[sda], ch[scl], inv)
        frames, b0, b1 = uart_frames(ch[tx], bit)
        good = [f[1:] for f in frames if len(f) == 16 and f[0] == 0xB7
                and crc16(f[1:14]) == f[14] | f[15] << 8]
        d2 = next(f for f in good if f[0] == 0xD2)
        byidx = collections.defaultdict(list)
        for f in good:
            if f[0] == kind:
                byidx[f[1]].append(f[3:11])
        single = {i: v[0] for i, v in byidx.items() if len(v) == 1}
        dropped.append({i: v for i, v in byidx.items() if len(v) > 1})
        captures.append((keys, single))
        print(name, "keys", bytes(keys).hex(), "bit %.0f->%.0f ns" % (b0, b1),
              "headers", len(frames), "crc-ok", len(good),
              "duplicate indices", len(dropped[-1]), "used", len(single))

    cands = list(rom_candidates(z.read("reader.bin"), text("continuity.csv"), text("code-probe.csv")))
    print("rom candidates", len(cands))
    cache = {}
    for a, rom in cands:
        tables = rom[0x2000:0x2250]
        if tables not in cache:
            rows, pairs = equations(rom, captures)
            piv, bad = eliminate(rows)
            cache[tables] = piv, bad, pairs
            print("table bank: equations", len(rows), "rank", len(piv), "contradictions", bad)
        piv, bad, pairs = cache[tables]
        if bad:
            continue
        ram, merged = back_substitute(piv, pairs)
        dec = Decoder(rom)
        if dec.group(ram, 0, 7) is None:
            continue
        print("A12,A13,A14 ->", a[12], a[13], a[14])
        ram = split_pairs(dec, ram, pairs, merged, d2)
        stream = b""
        for first in (65528, 0, 8, 16, 24):
            g = dec.group(ram, first)
            keep = g and {r[3] for r in g} == {0}
            print("group", first, "complete" if keep else "rejected")
            if keep:
                stream += b"".join(struct.pack("<6H", s, *adc, t1) for s, adc, t1, _ in g)
        print(len(stream), "bytes")
        print("BYPASS_CTF{%s}" % hashlib.sha256(stream).hexdigest())
        if "--check-duplicates" in sys.argv:
            for m, dup in enumerate(dropped):
                for i, v in dup.items():
                    res = []
                    for body in v:
                        caps = [(captures[k][0], {i: body} if k == m else {}) for k in (0, 1)]
                        rows, _ = equations(rom, caps)
                        res.append(eliminate_against(rows, piv))
                    print("capture", m + 1, "index", i, "contradictions per copy", res)
        return


def eliminate_against(rows, pivots):
    bad = 0
    for m in rows:
        while m & MASK:
            h = (m & MASK).bit_length() - 1
            if h not in pivots:
                break
            m ^= pivots[h]
        else:
            bad += m >> NVAR
    return bad


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "The_Last_Witness.zip")
