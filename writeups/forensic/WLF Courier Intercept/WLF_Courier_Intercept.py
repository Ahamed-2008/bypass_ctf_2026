#!/usr/bin/env python3
"""WLF Courier Intercept solver (BYPASS CTF). Standard library only.
Usage: python3 WLF_Courier_Intercept.py WLF_Courier_Intercept3.pcap
"""
import sys, re, json, zlib, hmac, hashlib, base64, struct, itertools
from collections import Counter, defaultdict

sha = lambda b: hashlib.sha256(b).hexdigest()
csv = lambda v: ','.join(map(str, v))


# ---------- capture: IPv4 reassembly, radio frames, notebook ----------
def reassemble(path):
    raw = open(path, 'rb').read()
    frags, pos = defaultdict(dict), 24
    while pos < len(raw):
        n = struct.unpack_from('<I', raw, pos + 8)[0]
        pkt = raw[pos + 16:pos + 16 + n]
        pos += 16 + n
        if pkt[12:14] != b'\x08\x00':
            continue
        ip = pkt[14:]
        ihl = (ip[0] & 15) * 4
        total, ident, off = struct.unpack_from('>HHH', ip, 2)
        frags[ip[12:16], ip[16:20], ip[9], ident][(off & 0x1fff) * 8] = ip[ihl:total]
    return [b''.join(f[o] for o in sorted(f))[8:] for f in frags.values()]  # strip UDP header


def open_capture(path):
    ctl, notes, frames = None, {}, []
    for p in reassemble(path):
        if p[:4] == b'WLCC':
            text = p[p.index(b'{'):].decode('latin1')
            ctl = json.JSONDecoder().raw_decode(text)[0]
        elif p[:4] == b'NOTE' and zlib.crc32(p[:-4]) == int.from_bytes(p[-4:], 'big'):
            notes[int.from_bytes(p[4:8], 'big')] = p[8:-4]
        elif p[:4] == b'WLC4' and zlib.crc32(p[:-4]) == int.from_bytes(p[-4:], 'big'):
            frames.append(p)

    token = b''
    for st in sorted(ctl['streams'], key=lambda s: s['id']):
        mask = bytes(a ^ b for a, b in zip(*map(bytes.fromhex, st['calibration'][0])))
        out = {}
        for f in frames:
            if f[4] != st['id'] or f[7] != st['epoch']:
                continue
            i = (int.from_bytes(f[5:7], 'big') - st['start_sequence']) % 65536
            out[i] = bytes(f[8 + j] ^ mask[(2 * i + j) % 4] for j in (0, 1))
        data = b''.join(out[i] for i in sorted(out))
        assert sha(data) == st['sha256'], 'stream %d' % st['id']
        token += data

    book = b''.join(notes[i] for i in sorted(notes))
    assert sha(book) == ctl['notebook_sha256']
    return token.hex(), json.loads(book)


def unseal(note, answer, salt):
    key = hashlib.sha256(answer.encode() + salt).digest()
    body, n = base64.b64decode(note['body']), note['number']
    ks = b''.join(hmac.new(key, struct.pack('>HI', n, c), 'sha256').digest()
                  for c in range(len(body) // 32 + 1))
    plain = zlib.decompress(bytes(a ^ b for a, b in zip(body, ks)))
    assert sha(plain) == note['sha256'], 'note %d' % n
    return plain


# ---------- finite field helpers ----------
def solve_mod(M, b, p):
    n = len(M[0])
    A = [r[:] + [y] for r, y in zip(M, b)]
    r, pivots = 0, []
    for c in range(n):
        k = next((i for i in range(r, len(A)) if A[i][c] % p), None)
        if k is None:
            continue
        A[r], A[k] = A[k], A[r]
        inv = pow(A[r][c], -1, p)
        A[r] = [v * inv % p for v in A[r]]
        for i in range(len(A)):
            if i != r and A[i][c]:
                f = A[i][c]
                A[i] = [(u - f * v) % p for u, v in zip(A[i], A[r])]
        pivots.append(c)
        r += 1
    if any(not any(R[:-1]) and R[-1] for R in A):
        return None
    x = [0] * n
    for i, c in enumerate(pivots):
        x[c] = A[i][-1]
    return x


def poly(f, x, p):
    r = 0
    for c in reversed(f):
        r = (r * x + c) % p
    return r


def berlekamp_welch(xs, ys, k, e, p):
    M = [[pow(x, i, p) for i in range(k + e)] + [-y * pow(x, i, p) % p for i in range(e)]
         for x, y in zip(xs, ys)]
    s = solve_mod(M, [y * pow(x, e, p) % p for x, y in zip(xs, ys)], p)
    if s is None:
        return None
    a, d = s[:k + e], s[k + e:] + [1]
    q = [0] * max(1, len(a) - len(d) + 1)
    for i in range(len(a) - len(d), -1, -1):
        q[i] = a[i + len(d) - 1]
        for j, c in enumerate(d):
            a[i + j] = (a[i + j] - q[i] * c) % p
    return None if any(a) else q[:k]


# ---------- the 16 puzzles (E = evidence list of the note) ----------
def p1(E):  # two shuffled polynomials
    r, p = E[0]['json']['rows'], 65537
    R = [(a['x'], *a['unordered_pair']) for a in r if a['unordered_pair']]
    S = berlekamp_welch([a[0] for a in R], [(a[1] + a[2]) % p for a in R], 8, 9, p)
    bad = sorted(a[0] for a in R if poly(S, a[0], p) != (a[1] + a[2]) % p)
    G = [a for a in R if a[0] not in bad]
    Q = solve_mod([[pow(a[0], i, p) for i in range(15)] for a in G],
                  [(a[1] - a[2]) ** 2 % p for a in G], p)  # (f-g)^2
    lead = next(x for x in range(1, p) if x * x % p == Q[14])
    d = [0] * 7 + [lead]
    for i in range(6, -1, -1):
        s = sum(d[j] * d[7 + i - j] for j in range(i + 1, 7)) % p
        d[i] = (Q[7 + i] - s) * pow(2 * lead, -1, p) % p
    half = pow(2, -1, p)
    f = [(a + b) * half % p for a, b in zip(S, d)]
    g = [(a - b) * half % p for a, b in zip(S, d)]
    f, g = sorted([f, g])
    return '|'.join([csv(f), csv(g), csv(bad)])


def p2(E):  # Huffman with two burst errors and 4-lane interleave
    r = E[0]['json']
    bits = [int(c) for c in r['transmitted_bits']]
    n = len(bits)
    missing = sorted(k for k, v in r['partial_lengths'].items() if v is None)
    order = [i for lane in range(4) for i in range(lane, n, 4)]
    W = [[(s, l) for l in r['burst_lengths'] for s in range(w[0], w[1] - l + 1)]
         for w in r['burst_windows']]
    for perm in set(itertools.permutations(r['erased_length_multiset'])):
        L = dict(r['partial_lengths'], **dict(zip(missing, perm)))
        code, prev, table = 0, 0, {}
        for ln, ch in sorted((v, k) for k, v in L.items()):
            code <<= ln - prev
            prev = ln
            table[ln, code] = ch
            code += 1
        for x, y in itertools.product(*W):
            t = bits[:]
            for s, l in (x, y):
                for i in range(s, s + l):
                    t[i] ^= 1
            o = [0] * n
            for i, q in enumerate(order):
                o[q] = t[i]
            c = l = 0
            out = ''
            for z in o:
                c, l = c * 2 + z, l + 1
                if (l, c) in table:
                    out += table[l, c]
                    c = l = 0
                elif l > 9:
                    break
            if l == 0 and len(out) == r['plaintext_length'] and zlib.crc32(out.encode()) == r['crc32']:
                return '%s|%d:%d,%d:%d|' % (out, *x, *y) + csv(f'{k}:{v}' for k, v in zip(missing, perm))


def p3(E):  # Reed-Solomon shards over F257
    groups = defaultdict(list)
    for e in E:
        if 'base64' in e:
            b = base64.b64decode(e['base64'])
            groups[b[:10]].append((b[10], struct.unpack('>20H', b[11:]), e['name'][7:-4]))
    bad, chunks = set(), {}
    for rows in groups.values():
        xs, cols = [r[0] for r in rows], []
        for c in range(20):
            f = berlekamp_welch(xs, [r[1][c] for r in rows], 8, 2, 257)
            cols.append(f)
            bad |= {r[2] for r in rows if poly(f, r[0], 257) != r[1][c]}
        d = bytes(cols[c][i] for i in range(8) for c in range(20))
        n = d[1]  # index:u8, length:u8, text, crc32
        assert zlib.crc32(d[:n + 2]) == int.from_bytes(d[n + 2:n + 6], 'big')
        chunks[d[0]] = d[2:n + 2].decode()
    return ''.join(chunks[i] for i in sorted(chunks)) + '|' + csv(sorted(bad))


def p4(E):  # BWT + move-to-front + run lengths
    card, cal = E[0]['json'], E[1]['json']
    table = [None] * 95
    for w in cal['witnesses']:
        table[w['index']] = Counter(w['observations']).most_common(1)[0][0]
    holes = [i for i in range(95) if table[i] is None]
    if holes:
        table[holes[0]] = (set(cal['possible_characters']) - set(table)).pop()
    blocks = {}
    for e in E[2:]:
        b = base64.b64decode(e['base64'])
        crc, size, runs = int.from_bytes(b[:4], 'big'), int.from_bytes(b[4:6], 'big'), b[7:]
        if len(runs) % 2 or 0 in runs[::2] or max(runs[1::2]) > 94 or sum(runs[::2]) != size:
            continue
        t, out = table[:], []
        for count, idx in zip(runs[::2], runs[1::2]):
            for _ in range(count):  # the run repeats the INDEX, not the character
                ch = t.pop(idx)
                t.insert(0, ch)
                out.append(ch)
        order = sorted(range(size), key=lambda i: out[i])
        for row in range(size):
            s, q = [], row
            for _ in range(size):
                q = order[q]
                s.append(out[q])
            if zlib.crc32(bytes(s)) == crc:
                blocks[bytes(s), b[6]] = crc

    def chains(need, i):
        for (s, parent), crc in blocks.items():
            if int(s[:2]) != i:
                continue
            want = card['terminal_crc32'] if i == card['parts'] - 1 else None
            if (want is not None and crc != want) or (want is None and crc & 255 != need):
                continue
            if i == 0:
                yield [s]
            else:
                for head in chains(parent, i - 1):
                    yield head + [s]

    for chain in chains(None, card['parts'] - 1):
        msg = b''.join(x[3:] for x in chain)
        if card['archive_sha256'] in (sha(msg), sha(b''.join(chain))):
            return msg.decode()


def p5(E):  # recorder clocks
    j = E[0]['json']
    cal = defaultdict(list)
    for c in j['calibration']:
        cal[c['device']].append((c['reference'], c['raw']))
    par = {}
    for dev, v in sorted(cal.items()):
        found = []
        for g in range(1, 12):
            for period in range(2, 2000):
                bias, hits = Counter(r - g * t - t // period for t, r in v).most_common(1)[0]
                if hits >= len(v) - 5:
                    found.append((hits, g, bias, period))
        par[dev] = max(found)[1:]
    events = []
    for e in j['events']:
        g, b, period = par[e['device']]
        r = e['raw']
        t = [t for t in range(max(0, (r - b) // (g + 1) - 3), (r - b) // g + 3)
             if g * t + b + t // period == r]
        assert len(t) == 1
        events.append((t[0], e['id']))
    return csv(i for _, i in sorted(events)) + '|' + ';'.join(
        f'{d}:{csv(v)}' for d, v in par.items())


def p6(E):  # convolutional code: recover masks, then Viterbi
    cap, train = E[0]['json'], E[1]['json']['training']
    parity = lambda v: bin(v).count('1') & 1
    samples = []
    for e in train:
        h = 0
        for i, bit in enumerate(e['input']):
            x = h << 1 | int(bit)
            h = x & 15
            samples.append((x, e['output'][3 * i:3 * i + 3]))
    masks, pol = [], []
    for ch in range(3):
        _, m, q = max((sum(parity(x & m) ^ q == int(o[ch]) for x, o in samples), m, q)
                      for m in range(1, 32) for q in (0, 1))
        masks.append(m)
        pol.append(q)
    y = [int(c) for c in cap['encoded']]
    states = {0: (0, ())}
    for i in range(0, len(y), 3):
        new = {}
        for h, (cost, path) in states.items():
            for bit in (0, 1):
                x = h << 1 | bit
                d = cost + sum(parity(x & masks[k]) ^ pol[k] ^ y[i + k] for k in range(3))
                if x & 15 not in new or d < new[x & 15][0]:
                    new[x & 15] = (d, (path, bit))
        states = new
    path, bits = states[0][1], []
    while path:
        path, bit = path
        bits.append(bit)
    bits = bits[::-1][:-cap['tail_bits']]
    s = int(''.join(map(str, bits)), 2).to_bytes(cap['payload_bytes'], 'big')
    assert zlib.crc32(s[:-4]) == int.from_bytes(s[-4:], 'big')
    return s[:-4].decode() + '|' + csv(masks) + '|' + ''.join(map(str, pol))


def p7(E):  # minimum-cost hidden state path
    j = E[0]['json']
    T, Em, obs = j['transition_cost'], j['emission_cost'], j['observations']
    k = range(len(j['states']))
    V = [0 if s == j['terminal'] else 10 ** 9 for s in k]
    back = []
    for o in reversed(obs[1:]):
        best = [min((T[a][b] + Em[b][o] + V[b], b) for b in k) for a in k]
        V = [c for c, _ in best]
        back.append([b for _, b in best])
    cost, s = min((T[j['start']][b] + Em[b][obs[0]] + V[b], b) for b in k)
    path = [s]
    for nxt in reversed(back):
        path.append(nxt[path[-1]])
    return f'{cost}|' + ''.join(j['states'][x] for x in path)


def p8(E):  # damaged inscriptions
    j = E[0]['json']
    A, L = j['alphabet'], j['original_length']

    def dist(a, b):
        prev = list(range(len(b) + 1))
        for i, x in enumerate(a, 1):
            cur = [i]
            for k, y in enumerate(b, 1):
                cur.append(min(prev[k] + 1, cur[-1] + 1, prev[k - 1] + (x != y)))
            prev = cur
        return prev[-1]

    res = {}
    for r in j['records']:
        c = max(r['copies'], key=len)
        base = ({c[:i] + c[i + 1:] for i in range(len(c))} if len(c) > L
                else {c[:i] + a + c[i:] for i in range(len(c) + 1) for a in A})
        cand = {b[:i] + a + b[i + 1:] for b in base for i in range(L) for a in A}
        cand = [s for s in cand if zlib.crc32(s.encode()) == r['crc32']
                and all(dist(s, x) <= 2 for x in r['copies'])]
        assert len(cand) == 1
        res[r['index']] = cand[0]
    return ''.join(res[i] for i in sorted(res))


def p9(E):  # sequence alignment with lexicographic tie-break
    j = E[0]['json']
    a, b = j['first'], j['second']
    S, D, I = j['substitution'], j['deletion'], j['insertion']
    n, m = len(a), len(b)
    V = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(n, -1, -1):
        for k in range(m, -1, -1):
            c = [(0, '')] if (i, k) == (n, m) else []
            if i < n:
                c.append((V[i + 1][k][0] + D[a[i]], 'D' + V[i + 1][k][1]))
            if k < m:
                c.append((V[i][k + 1][0] + I[b[k]], 'I' + V[i][k + 1][1]))
            if i < n and k < m:
                c.append((V[i + 1][k + 1][0] + S[a[i]][b[k]], 'M' + V[i + 1][k + 1][1]))
            V[i][k] = min(c)
    return '%d|%s' % V[0][0]


def p10(E):  # circular convolution over F257
    j = E[0]['json']
    circ = lambda v: [[v[(i - k) % 17] for k in range(17)] for i in range(17)]
    keys = Counter(tuple(s) for x, y in j['probes'] if (s := solve_mod(circ(x), y, 257)))
    kernel = keys.most_common(1)[0][0]
    msg = bytes(v % 256 for t in j['target'] for v in solve_mod(circ(kernel), t, 257)).rstrip(b'\0')
    assert sha(msg) == j['answer_sha256']
    return msg.decode()


def p11(E):  # degree-11 polynomial with 9 errors
    j = E[0]['json']
    p = j['p']
    pos = {((x * x + 17 * x + 9) % p, (x ** 3 + 3 * x) % p): x for x in range(1, 101)}
    xs = [pos[a, b] for a, b, _ in j['shares']]
    f = berlekamp_welch(xs, [s[2] for s in j['shares']], 12, 9, p)
    assert sha(csv(f).encode()) == j['answer_sha256']
    return csv(f)


def p12(E):  # hidden power of a 43-cycle
    j = E[0]['json']
    inv = {c: b for _, b, c in j['probes']}
    return csv(inv[t] for t in j['target'])


def p13(E):  # base32 with a permuted alphabet
    card = E[0]['json']
    m = {}
    for e in card['examples']:
        std = base64.b32encode(bytes.fromhex(e['raw'])).decode().rstrip('=')
        m.update(zip(e['encoded'], std))
    good = {r['order']: r['content'] for r in E[1]['json']
            if zlib.crc32(r['content'].encode()) == r['crc32']}
    s = ''.join(m[c] for o in sorted(good) for c in good[o])
    d = base64.b32decode(s + '=' * (-len(s) % 8))
    assert sha(d) == card['archive_sha256']
    return d[256:304].decode()


def p14(E):  # permuted and masked bit planes
    card = E[0]['json']
    out = bytearray(card['size'])
    for o in range(8):
        _, src, flip = max((sum((a >> s & 1) ^ f == (b >> o & 1) for a, b in card['samples']), s, f)
                           for s in range(8) for f in (0, 1))
        rle = base64.b64decode(E[1 + o]['base64'])
        bits = []
        for i in range(0, len(rle), 5):
            bits += [rle[i]] * struct.unpack_from('<I', rle, i + 1)[0]
        for i in range(card['size']):
            out[i] |= (bits[i] ^ flip) << src
    assert sha(out) == card['archive_sha256']
    return out[256:304].decode()


def p15(E):  # hash-linked scan records
    j = E[0]['json']
    d, nodes = base64.b64decode(j['image']), {}
    for m in re.finditer(b'(?=\x9dSR)', d):
        i = m.start() + 3
        if i + 22 >= len(d):
            continue
        e = i + 23 + d[i + 22]
        body, dig, crc = d[i:e], d[e:e + 16], d[e + 16:e + 20]
        if (len(crc) == 4 and hashlib.sha256(body).digest()[:16] == dig
                and zlib.crc32(body + dig) == int.from_bytes(crc, 'big')):
            nodes[dig] = body[6:22], body[23:]
    g, out = bytes.fromhex(j['terminal']), []
    while any(g):
        g, payload = nodes[g]
        out.append(payload)
    msg = b''.join(reversed(out))
    assert sha(msg) == j['answer_sha256']
    return msg.decode()


def p16(E):  # fragmented, hash-linked frames
    j = E[0]['json']
    groups = defaultdict(lambda: defaultdict(set))
    for h in j['pages']:
        b = bytes.fromhex(h)
        if zlib.crc32(b[:-4]) == int.from_bytes(b[-4:], 'little'):
            groups[b[:4]][b[4]].add(b[6:-4])
    nodes = {}
    for frags in groups.values():
        for t in itertools.product(*[frags[i] for i in sorted(frags)]):
            x = b''.join(t)
            if (len(x) == 38 and zlib.crc32(x[:-4]) == int.from_bytes(x[-4:], 'little')
                    and hashlib.blake2s(x[:22], digest_size=12).digest() == x[22:34]):
                nodes[x[22:34]] = x
    g, out = bytes.fromhex(j['terminal']), []
    while any(g):
        x = nodes[g]
        out.append(x[14:22])
        g = x[2:14]
    msg = b''.join(reversed(out))
    assert sha(msg) == j['answer_sha256']
    return msg.decode()


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    answer, book = open_capture(sys.argv[1])
    print('[+] token recovered, notebook verified')
    salt = bytes.fromhex(book['salt'])
    solvers = [p1, p2, p3, p4, p5, p6, p7, p8, p9, p10, p11, p12, p13, p14, p15, p16]
    for note in book['pages']:
        plain = unseal(note, answer, salt)
        n = note['number']
        print(f'[+] note {n} opened', flush=True)
        if n == len(book['pages']):
            print('\n' + plain.decode())
            return
        answer = solvers[n - 1](json.loads(plain)['evidence'])


if __name__ == '__main__':
    main()
