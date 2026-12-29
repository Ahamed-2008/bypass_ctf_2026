import sys, struct, json, zlib, hashlib, base64, io, wave, random, itertools
from collections import Counter, defaultdict
from fractions import Fraction as Q
from math import isqrt
import numpy as np
from sympy.ntheory import sqrt_mod


def datagrams(pcap):
    groups = defaultdict(list)
    o = 24
    while o < len(pcap):
        n = struct.unpack('<I', pcap[o + 8:o + 12])[0]
        ip = pcap[o + 30:o + 16 + n]
        o += 16 + n
        hl = (ip[0] & 15) * 4
        total, ident, frag = struct.unpack('>HHH', ip[2:8])
        groups[(ip[12:20], ip[9], ident)].append(((frag & 0x1fff) * 8, ip[hl:total]))
    for (addr, _, _), frags in groups.items():
        buf = bytearray(max(off + len(b) for off, b in frags))
        for off, b in frags:
            buf[off:off + len(b)] = b
        yield addr[3], bytes(buf[8:])


def outer(pcap):
    grams = list(datagrams(pcap))
    man = next(d for src, d in grams if src == 1)
    man = json.loads(man[man.index(b'{'):])
    flows = {f['stream']: f for f in man['flows']}
    parts = defaultdict(dict)
    for src, d in grams:
        if d[:3] != b'SR9':
            continue
        s, seq, epoch, n = struct.unpack('>BHBH', d[3:9])
        if epoch != flows[s]['epoch'] or zlib.crc32(d[:9 + n]) != int.from_bytes(d[9 + n:13 + n], 'big'):
            continue
        parts[s][(seq - flows[s]['first_seq']) % 65536] = d[9:9 + n]
    streams = []
    for s, f in sorted(flows.items()):
        plain, seen = map(bytes.fromhex, f['calibration'][0])
        mask = bytes(a ^ b for a, b in zip(plain, seen))
        body = b''.join(bytes(c ^ mask[(i + j) % 8] for j, c in enumerate(parts[s][i])) for i in sorted(parts[s]))
        assert hashlib.sha256(body).hexdigest() == f['sha256']
        streams.append(body)
    packed = bytes(v for row in itertools.zip_longest(*streams) for v in row if v is not None)
    inner = zlib.decompress(packed)
    assert hashlib.sha256(inner).hexdigest() == man['archive_sha256']
    return inner


def middle(pcap):
    recs_, ctl = defaultdict(lambda: defaultdict(set)), None
    for _, d in datagrams(pcap):
        if d[:4] == b'LDC3':
            ctl = json.loads(d[4:])
        if d[:4] not in (b'LDP3', b'LDA3'):
            continue
        seq, part, total, n = struct.unpack('>4H', d[4:12])
        if zlib.crc32(d[:12 + n]) == int.from_bytes(d[12 + n:16 + n], 'big'):
            recs_[(d[:4], seq)][part].add(d[12:12 + n])
    for combo in itertools.product(*[v for _, v in sorted(recs_[(b'LDP3', 0)].items())]):
        c = b''.join(combo)
        if hashlib.sha256(c).hexdigest() == ctl['anchor_sha256']:
            dispatch = zlib.decompress(c).decode()
    arc = {seq: b''.join(min(v) for _, v in sorted(p.items())) for (tag, seq), p in recs_.items() if tag == b'LDA3'}
    return dispatch, arc


def unlock(c, n, prev):
    ks = hashlib.shake_256(b'SR' + n.to_bytes(4, 'big') + prev.encode()).digest(len(c))
    return zlib.decompress(bytes(a ^ b for a, b in zip(c, ks)))


def recs(x):
    o = 4
    R = []
    while o < len(x):
        L, = struct.unpack('<I', x[o:o + 4])
        R.append(json.loads(x[o + 4:o + 4 + L]))
        o += 4 + L
    return R


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def solvep(A, b, P):
    n = len(A[0])
    M = [[x % P for x in r] + [v % P] for r, v in zip(A, b)]
    piv = []
    r = 0
    for c in range(n):
        q = next((i for i in range(r, len(M)) if M[i][c]), None)
        if q is None:
            continue
        M[r], M[q] = (M[q], M[r])
        iv = pow(M[r][c], -1, P)
        M[r] = [x * iv % P for x in M[r]]
        for i in range(len(M)):
            if i != r and M[i][c]:
                f = M[i][c]
                M[i] = [(x - f * y) % P for x, y in zip(M[i], M[r])]
        piv.append(c)
        r += 1
    s = [0] * n
    for i, c in enumerate(piv):
        s[c] = M[i][n]
    return (s, len(piv), all((m[n] == 0 for m in M[r:])))


def bw(pts, k, e, P):
    A = [[pow(x, i, P) for i in range(k + e)] + [-y * pow(x, i, P) % P for i in range(e)] for x, y in pts]
    s, _, _ = solvep(A, [y * pow(x, e, P) % P for x, y in pts], P)
    Q = s[:k + e]
    E = s[k + e:] + [1]
    q = [0] * k
    for i in range(k - 1, -1, -1):
        q[i] = Q[i + e] % P
        for t in range(e + 1):
            Q[i + t] = (Q[i + t] - q[i] * E[t]) % P
    assert not any(Q)
    return q


def pev(q, x, P):
    r = 0
    for c in reversed(q):
        r = (r * x + c) % P
    return r


def s1(R):
    j = R[0]['observations'][0]['json']
    par = {}
    for d in sorted({c['device'] for c in j['calibration']}):
        c = [(x['reference'], x['raw']) for x in j['calibration'] if x['device'] == d]
        S = []
        for g in j['gain_options']:
            for p in range(j['step_period_bounds'][0], j['step_period_bounds'][1] + 1):
                for b, n in Counter((r - g * t - t // p for t, r in c)).items():
                    S.append((n, g, b, p))
        S.sort(reverse=True)
        par[d] = S[0][1:]
    ev = []
    for e in j['events']:
        g, b, p = par[e['device']]
        r = e['raw']
        t0 = int((r - b) / (g + 1 / p))
        T = [t for t in range(t0 - 5, t0 + 6) if g * t + b + t // p == r]
        assert len(T) == 1, (e, T)
        ev.append((T[0], e['id']))
    ev.sort()
    assert len({t for t, _ in ev}) == len(ev)
    a1 = ','.join((i for _, i in ev)) + '|' + ';'.join((f'{d}:{g},{b},{p}' for d, (g, b, p) in par.items()))
    j = R[1]['observations'][0]['json']
    P = j['p']
    X = {((x * x + 17 * x + 9) % P, (x ** 3 + 3 * x) % P): x for x in range(1, 101)}
    pts = [(X[a, b], v) for a, b, v in j['shares']]
    q = bw(pts, 12, 9, P)
    a2 = ','.join(map(str, q))
    return [a1, a2]


def s2(R):
    O = {o['name']: o for o in R[0]['observations']}
    cap = O['capture.json']['json']
    kn = O['known-experiments.json']['json']
    par = lambda v: bin(v).count('1') & 1
    ms = []
    for ch in range(3):
        S = []
        for m in range(1, 32):
            n = 0
            tot = 0
            for t in kn['training']:
                h = 0
                for i, b in enumerate(t['input']):
                    x = h << 1 | int(b)
                    n += par(x & m) != int(t['output'][3 * i + ch])
                    tot += 1
                    h = x & 15
            S += [(n, m, 0), (tot - n, m, 1)]
        S.sort()
        ms.append(S[0][1:])
    enc = cap['encoded']
    N = len(enc) // 3
    INF = 10 ** 9
    c = [0] + [INF] * 15
    bk = []
    for i in range(N):
        y = [int(v) for v in enc[3 * i:3 * i + 3]]
        n = [INF] * 16
        b = [None] * 16
        for h in range(16):
            if c[h] >= INF:
                continue
            for u in (0, 1):
                x = h << 1 | u
                w = c[h] + sum((par(x & m) ^ p != v for (m, p), v in zip(ms, y)))
                if w < n[x & 15]:
                    n[x & 15] = w
                    b[x & 15] = (h, u)
        c = n
        bk.append(b)
    s = 0
    bits = []
    for b in reversed(bk):
        s, u = b[s]
        bits.append(u)
    bits = bits[::-1]
    bits = bits[:-4]
    D = bytes((int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)))
    a1 = f"{D[:-4].decode()}|{','.join((str(m) for m, _ in ms))}|{''.join((str(p) for _, p in ms))}"
    fr = []
    for o in R[1]['observations']:
        if 'json' in o:
            continue
        d = base64.b64decode(o['base64'])
        q, pc, L, cr = struct.unpack('>HIHI', d[:12])
        b = d[12:]
        pr = 0
        out = bytearray()
        for v in b:
            pr = v ^ pr ^ (pc ^ q * 41) & 255
            out.append(pr)
        g = len(b) == L and zlib.crc32(out) == cr
        if g:
            fr.append((q, pc, cr, bytes(out)))
    fr.sort()
    data = b''.join((x[3] for x in fr))
    a2 = data[256:304].decode()
    return [a1, a2]


def s3(R):
    j = R[0]['observations'][0]['json']
    T = j['transition_cost']
    E = j['emission_cost']
    O = j['observations']
    n = len(O)
    K = len(j['states'])
    f = [[10 ** 9] * K for _ in O]
    f[-1][j['terminal']] = E[j['terminal']][O[-1]]
    for i in range(n - 2, -1, -1):
        for s in range(K):
            f[i][s] = E[s][O[i]] + min((T[s][t] + f[i + 1][t] for t in range(K)))
    p = j['start']
    path = ''
    for i in range(n):
        s = min(range(K), key=lambda t: (T[p][t] + f[i][t], t))
        if i == 0:
            opt = T[p][s] + f[0][s]
        path += j['states'][s]
        p = s
    a1 = f'{opt}|{path}'
    j = R[1]['observations'][0]['json']
    A = {}

    def d(st, k, b):
        o = []
        for v in b:
            st = v ^ st ^ k
            o.append(st)
        return bytes(o)
    seqs = sorted({r[0] for r in j['rows']})
    for q in seqs:
        rows = [r for r in j['rows'] if r[0] == q]
        C = [sorted({r[3][i] for r in rows}) for i in range(8)]
        S = {d(rows[0][2], rows[0][1], b) for b in itertools.product(*C)}
        S = {s for s in S if zlib.crc32(s) == rows[0][4]}
        A[q] = S.pop()
    a2 = b''.join((A[q] for q in seqs)).decode()
    return [a1, a2]


def s4(R):
    j = R[0]['observations'][0]['json']
    P = j['p']
    N = 17
    circ = lambda v: [[v[(i - t) % N] for t in range(N)] for i in range(N)]
    ks = []
    for x, y in j['probes']:
        k, r, ok = solvep(circ(x), y, P)
        ks.append(tuple(k))
    c = Counter(ks).most_common(3)
    k = c[0][0]
    m = b''
    for t in j['target']:
        x, r, ok = solvep(circ(k), t, P)
        m += bytes((v % 256 for v in x))
    a1 = m.rstrip(b'\x00').decode('latin1')
    O = {o['name']: o for o in R[1]['observations']}
    card = O['receiver-card.json']['json']

    def wav(n):
        w = wave.open(io.BytesIO(base64.b64decode(O[n]['base64'])))
        return np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, w.getnchannels()).astype(float)
    p = wav('pilot.wav')
    d = p[:, 0] - p[:, 1]
    nz = np.flatnonzero(d)
    b1 = nz[np.flatnonzero(np.diff(nz) > 20)[0]] - nz[0] + 1
    r = wav('receiver.wav')
    d = r[:, 0] - r[:, 1]
    A = card['alphabet']
    k = b1 / card['nominal_pilot_samples'][0]
    D = [round(v * k) for v in card['nominal_pilot_samples']]
    F = np.array(card['low_nominal_hz'] + card['high_nominal_hz']) / k
    n = np.arange(len(d))
    cs = np.vstack([np.zeros((1, 12), complex), np.cumsum(d[:, None] * np.exp(-2j * np.pi * np.outer(n, F) / 8000), 0)])

    def run(st, ph, cnt):
        out = ''
        E = 0
        t = st
        for i in range(cnt):
            L = D[(i + ph) % 2]
            if t + L > len(d):
                return ('', -1)
            e = np.abs(cs[t + L] - cs[t]) / L
            a = e[:4].argmax()
            b = e[4:].argmax()
            out += A[a * 8 + b]
            E += e[a] + e[4 + b]
            t += L
        return (out, E)
    best = sorted(((run(s, p, 61)[1], s, p) for s in range(0, 1001, 2) for p in (0, 1)), reverse=True)[:6]
    for e, s, p in best:
        t = run(s, p, 61)[0]
        m = t[6:54]
        c = 0
        for x in t[54:]:
            c = c * 32 + A.index(x)
        if c == zlib.crc32(m.encode()):
            ok = m
    return [a1, ok]


def s5(R):
    O = {}
    for o in R[0]['observations']:
        O[o['name']] = o['json']
    H = O['headers.json']
    sy = next((v for k, v in H.items() if isinstance(v, list) and 'medium' in v[0]))
    off = {}
    for m in ('amber', 'obsidian'):
        c = Counter((s['raw'] - s['trusted'] for s in sy if s['medium'] == m))
        off[m] = c.most_common(1)[0][0]
    fr = {m: defaultdict(set) for m in off}
    for m in off:
        for f in O[m + '.json']['fragments']:
            fr[m][f['raw_time'] - off[m]].add(f['fragment'])
    V = []
    for h in H['headers']:
        A = set().union(*[fr['amber'].get(h['time'] + d, set()) for d in range(-2, 3)])
        B = set().union(*[fr['obsidian'].get(h['time'] + d, set()) for d in range(-2, 3)])
        for a in A:
            for b in B:
                if sha(f"{h['id']}|{h['sequence']}|{h['time']}|{a + b}|{h['parent']}") == h['digest']:
                    V.append((h, a + b))
    D = {h['digest']: (h, p) for h, p in V}
    term = next((v for k, v in H.items() if 'terminal' in k))
    cur = term
    ch = []
    while cur in D:
        ch.append(D[cur])
        cur = D[cur][0]['parent']
    ch.reverse()
    a1 = ','.join((h['id'] for h, _ in ch)) + '|' + sha(''.join((p for _, p in ch)))
    j = R[1]['observations'][0]['json']
    P = j['p']
    lane = dict(map(tuple, j['lane_calibration']))
    out = ''
    for s in range(8):
        r = [(lane[l], v) for q, l, v in j['packets'] if q == s]
        x, rk, ok = solvep([[pow(a, i, P) for i in range(6)] for a, _ in r], [v for _, v in r], P)
        out += bytes(x).decode('latin1')
    return [a1, out]


def s6(R):
    O = {o['name']: o for o in R[0]['observations']}
    c = O['terminal-card.json']['json']

    def wav(n):
        w = wave.open(io.BytesIO(base64.b64decode(O[n]['base64'])))
        return np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(float)
    tr = wav('training.wav')
    rx = wav('recording.wav')
    D = len(tr) // 32
    k = D / c['nominal_training_samples']
    F = np.array(c['nominal_frequency_candidates'])
    cb = {}
    for i, s in enumerate(c['training_symbols']):
        x = tr[i * D:(i + 1) * D]
        e = np.abs(np.exp(-2j * np.pi * np.outer(F / k, np.arange(D)) / 8000) @ x)
        cb[s] = tuple(sorted((int(v) for v in F[np.argsort(-e)[:2]])))
    n = np.arange(len(rx))
    cs = np.vstack([np.zeros((1, len(F)), complex), np.cumsum(rx[:, None] * np.exp(-2j * np.pi * np.outer(n, F / k) / 8000), 0)])
    A = c['alphabet']
    ix = np.array([[list(F).index(f) for f in cb[a]] for a in A])
    res = []

    def run(st, d0, d1, N):
        b = st + np.concatenate([[0], np.cumsum([d0 if i % 2 == 0 else d1 for i in range(N)])])
        if b[-1] > len(rx):
            return None
        e = np.abs(cs[b[1:]] - cs[b[:-1]]) / np.diff(b)[:, None]
        s = e[:, ix[:, 0]] + e[:, ix[:, 1]]
        return (s.max(1).sum(), ''.join((A[i] for i in s.argmax(1))))
    N = 6 + 64 + 7
    for dl in c['actual_duration_delta_candidates']:
        for sh in (D, D - dl):
            for d0, d1 in ((sh, sh + dl), (sh + dl, sh)):
                for st in range(0, 601, 4):
                    r = run(st, d0, d1, N)
                    if r:
                        res.append((r[0], st, d0, d1, r[1]))
    res.sort(reverse=True)
    msg = None
    for r in res[:5]:
        m = r[4][6:70]
        v = 0
        for ch in r[4][70:]:
            v = v * 32 + A.index(ch)
        if v == zlib.crc32(m.encode()) and (not msg):
            msg = m
    a1 = msg + '|' + ','.join(('%d/%d' % cb[a] for a in A))
    j = R[1]['observations']
    card = j[0]['json']
    cal = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in card['calibration']]
    L = [base64.b64decode(o['base64']) for o in j[1:]]
    n = len(L[0])
    out = bytearray(8 * n)
    for e in range(8):
        S = max((Counter((b[e] ^ a[p] for a, b in cal)).most_common(1)[0][::-1] + (p,) for p in range(8)))
        for i in range(n):
            out[8 * i + S[2]] = L[e][i] ^ S[1]
    d = bytes(out)[:card['size']]
    a2 = d[256:304].decode('latin1')
    return [a1, a2]


def s7(R):
    ob = R[0]['observations']
    card = ob[0]['json']
    S = defaultdict(dict)
    for o in ob[1:]:
        d = base64.b64decode(o['base64'])
        assert zlib.crc32(d[:-4]) == int.from_bytes(d[-4:], 'big')
        S[int.from_bytes(d[:2], 'big')][d[2]] = d[3:-4]
    out = b''
    for s in sorted(S):
        m = S[s]
        miss = [l for l in range(7) if l not in m]
        x = bytes(card['block_bytes'])
        for v in m.values():
            x = bytes((a ^ b for a, b in zip(x, v)))
        m[miss[0]] = x
        out += b''.join((m[i] for i in range(6)))
    out = out[:card['size']]
    a1 = out[256:304].decode('latin1')
    ob = R[1]['observations']
    card = ob[0]['json']
    B = {}
    for o in ob[1:]:
        d = base64.b64decode(o['base64'])
        for rev in 'AB':
            t, n, L, c = struct.unpack('<BBHI', d[:8]) if rev == 'A' else (lambda c, n, t, L: (t, n, L, c))(*struct.unpack('>IBBH', d[:8]))
            if L != len(d) - 8 or L % 2:
                continue
            b = [v ^ (t ^ n * 29) & 255 for v in d[8:]]
            p = bytearray()
            ok = True
            for i in range(0, L, 2):
                k, v = (b[i], b[i + 1]) if rev == 'A' else (b[i + 1], b[i])
                if k == 0:
                    ok = False
                    break
                p += bytes([v]) * k
            if not ok:
                continue
            pr = 0
            q = bytearray()
            for v in p:
                pr ^= v
                q.append(pr)
            if zlib.crc32(q) == c:
                B[t, n, c, bytes(q)] = 1
    low = defaultdict(list)
    for t, n, c, p in B:
        low[c & 255, n].append((t, n, c, p))
    sol = set()

    def dfs(node, pos, tail):
        if pos == 0:
            if node[0] == 0:
                x = b''.join(tail)
                if hashlib.sha256(x).hexdigest() == card['archive_sha256']:
                    sol.add(x)
            return
        for q in low[node[0], (pos - 1) % 8]:
            dfs(q, pos - 1, [q[3]] + tail)
    N = card['blocks']
    for b in B:
        if b[2] == card['terminal_crc32'] and b[1] == (N - 1) % 8:
            dfs(b, N - 1, [b[3]])
    a2 = sol.pop().decode()
    return [a1, a2]


def s8(R):
    j = R[0]['observations'][0]['json']
    pr = j['probes']
    T = next((v for k, v in j.items() if k not in ('probes', 'answer_sha256')))
    M = []
    for l in range(8):
        M.append(max(((sum((a >> l & 1 ^ b >> q & 1 ^ x == 0 for a, b in pr)), q, x) for q in range(8) for x in (0, 1))))
    N = []
    for v in T:
        w = sum(((v >> q & 1 ^ x) << l for l, (_, q, x) in enumerate(M)))
        b = [0] + [w >> i & 1 for i in range(7)]
        s = 0
        for i in range(1, 8):
            if b[i]:
                s ^= i
        if s:
            b[s] ^= 1
        N.append(b[3] * 8 + b[5] * 4 + b[6] * 2 + b[7])
    hi = bytes((N[i] * 16 + N[i + 1] for i in range(0, len(N), 2)))
    lo = bytes((N[i + 1] * 16 + N[i] for i in range(0, len(N), 2)))
    for c in (hi, lo):
        pass
    a1 = hi.decode('latin1')
    j = R[1]['observations'][0]['json']
    a, b, S, D, I = (j['first'], j['second'], j['substitution'], j['deletion'], j['insertion'])
    n, m = (len(a), len(b))
    f = [[10 ** 9] * (m + 2) for _ in range(n + 2)]
    f[n][m] = 0

    def op(i, k):
        r = []
        if i < n:
            r.append((D[a[i]] + f[i + 1][k], 'D', i + 1, k))
        if k < m:
            r.append((I[b[k]] + f[i][k + 1], 'I', i, k + 1))
        if i < n and k < m:
            r.append((S[a[i]][b[k]] + f[i + 1][k + 1], 'M', i + 1, k + 1))
        return min(r)
    for i in range(n, -1, -1):
        for k in range(m, -1, -1):
            if (i, k) != (n, m):
                f[i][k] = op(i, k)[0]
    i = k = 0
    s = ''
    while (i, k) != (n, m):
        _, o, i, k = op(i, k)
        s += o
    a2 = f'{f[0][0]}|{s}'
    return [a1, a2]


def s9(R):
    ob = R[0]['observations']
    O = {o['name']: o for o in ob}
    card = O['archive-card.json']['json']
    cal = O['codec-calibration.json']['json']
    t = {w['index']: Counter(w['observations']).most_common(1)[0] for w in cal['witnesses']}
    T = [t[i][0] for i in range(len(t))]
    B = []
    for o in ob:
        if 'base64' not in o:
            continue
        d = base64.b64decode(o['base64'])
        c, L, par = struct.unpack('>IHB', d[:7])
        r = d[7:]
        if len(r) % 2:
            continue
        ix = []
        ok = True
        for i in range(0, len(r), 2):
            if r[i] == 0 or r[i + 1] >= len(T):
                ok = False
                break
            ix += [r[i + 1]] * r[i]
        if not ok or len(ix) != L:
            continue
        l = T[:]
        s = bytearray()
        for i in ix:
            v = l.pop(i)
            l.insert(0, v)
            s.append(v)
        od = sorted(range(L), key=lambda i: (s[i], i))
        for p in range(L):
            q = p
            w = bytearray()
            for _ in range(L):
                q = od[q]
                w.append(s[q])
            if zlib.crc32(w) == c:
                B.append((c, par, bytes(w)))
                break
    B = sorted(set(B), key=lambda x: x[2])
    by = defaultdict(list)
    for c, p, w in B:
        by[int(w[:2])].append((c, p, w))
    sol = set()
    base = min(by)

    def dfs(k, n, tail):
        if k == base:
            if n[1] == 0:
                for x in (b''.join(tail), b''.join((w[3:] for w in tail))):
                    if hashlib.sha256(x).hexdigest() == card['archive_sha256']:
                        sol.add(b''.join((w[3:] for w in tail)).decode())
            return
        for q in by[k - 1]:
            if q[0] & 255 == n[1]:
                dfs(k - 1, q, [q[2]] + tail)
    for n in by[max(by)]:
        if n[0] == card['terminal_crc32']:
            dfs(max(by), n, [n[2]])
    a1 = sol.pop()
    O = {o['name']: o['json'] for o in R[1]['observations']}
    C = O['captures.json']
    cap = {r['channel']: r['captured'] for r in C['records']}
    res = []
    for ch in O['channel-calibration.json']['channels']:
        p = ch['modulus']
        V = ch['test_vectors']
        best = []
        for i in range(len(V)):
            for k in range(i):
                dx = (V[i][0] - V[k][0]) % p
                if dx:
                    g = (V[i][1] - V[k][1]) * pow(dx, -1, p) % p
                    b = (V[i][1] - g * V[k][0] * 0 - g * V[i][0]) % p
                    best.append((sum(((g * x + b - y) % p == 0 for x, y in V)), g, b))
        n, g, b = max(best)
        assert n >= 11, (ch['channel'], n)
        res.append((ch['channel'], p, (cap[ch['channel']] - b) * pow(g, -1, p) % p))

    def crt(rs):
        x, m = (0, 1)
        for _, p, r in rs:
            x += m * ((r - x) * pow(m, -1, p) % p)
            m *= p
        return x
    random.seed(1)
    x = None
    for tr in range(200000):
        y = crt(random.sample(res, 16))
        if y < 2 ** C['bit_limit'] and hashlib.sha256(y.to_bytes(19, 'big')).hexdigest() == C['sha256']:
            x = y
            break
    bad = [c for c, p, r in res if x % p != r]
    a2 = f"{x}|{','.join(bad)}"
    return [a1, a2]


def s10(R):
    O = {o['name']: o['json'] for o in R[0]['observations']}
    c = O['impulse-calibration.json']
    r = O['shuffled-ring.json']
    X = np.array([t[0] for t in c['trials']])
    Y = np.array([t[1] for t in c['trials']])
    n = len(Y)
    random.seed(2)
    best = (0,)
    A = np.hstack([X[:, 1:], np.ones((n, 1))])
    b = Y - X[:, 0]
    for _ in range(20000):
        s = random.sample(range(n), 9)
        try:
            w = np.linalg.solve(A[s], b[s])
        except Exception:
            continue
        w = np.rint(w)
        k = int((A @ w == b).sum())
        if k > best[0]:
            best = (k, [1] + [int(v) for v in w])
        if k >= n - c['faults']:
            break
    k = best[1][:9]
    bias = best[1][9]
    S = r['samples']
    H = r['history_oldest_first']
    sol = None
    for rot in range(len(S)):
        q = S[rot:] + S[:rot]
        h = H[:]
        o = []
        for y in q:
            v = y - bias - sum((k[i] * h[-i] for i in range(1, 9)))
            if not 32 <= v < 127:
                break
            h.append(v)
            o.append(v)
        else:
            if zlib.crc32(bytes(o)) == r['message_crc32']:
                sol = bytes(o).decode()
    a1 = sol + '|' + ','.join(map(str, k + [bias]))
    j = R[1]['observations'][0]['json']
    tb = [int(x) for x in j['transmitted_bits']]
    N = len(tb)
    L = j['lanes']
    pos = [i for l in range(L) for i in range(l, N, L)]
    un = sorted((k for k, v in j['partial_lengths'].items() if v is None))
    wins = j['burst_windows']
    n = j['plaintext_length']
    sols = []
    B = [[(s, l) for l in j['burst_lengths'] for s in range(a, b - l + 1)] for a, b in wins]
    var = []
    for b0 in B[0]:
        for b1 in B[1]:
            t = tb[:]
            for s, l in (b0, b1):
                for i in range(s, s + l):
                    t[i] ^= 1
            d = [0] * N
            for i, p in enumerate(pos):
                d[p] = t[i]
            var.append((b0, b1, ''.join(map(str, d))))
    for pm in sorted(set(itertools.permutations(j['erased_length_multiset']))):
        ln = dict(j['partial_lengths'])
        ln.update(zip(un, pm))
        code = {}
        v = 0
        pl = None
        for ch in sorted(ln, key=lambda c: (ln[c], c)):
            if pl is not None:
                v = v + 1 << ln[ch] - pl
            pl = ln[ch]
            code[format(v, '0%db' % pl)] = ch
        for b0, b1, s in var:
            i = 0
            o = []
            while i < N and len(o) < n:
                for l in (4, 5, 6, 7, 8):
                    ch = code.get(s[i:i + l])
                    if ch:
                        break
                if not ch:
                    break
                o.append(ch)
                i += l
            if i == N and len(o) == n and (zlib.crc32(''.join(o).encode()) == j['crc32']):
                sols.append(''.join(o) + '|' + ','.join(('%d:%d' % x for x in (b0, b1))) + '|' + ','.join(('%s:%d' % x for x in zip(un, pm))))
    return [a1, sols[0]]


def s11(R):
    j = R[0]['observations'][0]['json']
    F = {'ADD': lambda a, b: a + b & 255, 'SUB': lambda a, b: a - b & 255, 'MUL': lambda a, b: a * b & 255, 'XOR': lambda a, b: a ^ b, 'ROL': lambda a, b: (a << b % 8 | a >> 8 - b % 8) & 255, 'MIX': lambda a, b: 3 * a + 5 * b & 255}

    def ev(e, m):
        s = []
        for x in e:
            if isinstance(x, str):
                b = s.pop()
                a = s.pop()
                s.append(F[m[x]](a, b))
            else:
                s.append(x)
        assert len(s) == 1
        return s[0]
    T = j['operators']
    mk = next((k for k, v in j.items() if isinstance(v, list) and k not in ('operators', 'calibration')))
    S = sorted(((sum((ev(c['expression'], m) == c['result'] for c in j['calibration'])), i, m) for i, p in enumerate(itertools.permutations(F)) for m in [dict(zip(T, p))]), reverse=True)
    m = S[0][2]
    ms = bytes((ev(e, m) for e in j[mk]))
    a1 = ms.decode() + '|' + ','.join((f'{t}:{m[t]}' for t in sorted(T)))
    j = R[1]['observations'][0]['json']
    inv = {c: b for _, b, c in j['probes']}
    a2 = ','.join((str(inv[t]) for t in j['target']))
    return [a1, a2]


def s12(R):
    O = {o['name']: o['json'] for o in R[0]['observations']}
    c = O['capture.json']
    cal = O['codebook-calibration.json']

    def enc(n):
        b = [0] * 8
        b[3], b[5], b[6], b[7] = [n >> i & 1 for i in (3, 2, 1, 0)]
        b[1] = b[3] ^ b[5] ^ b[7]
        b[2] = b[3] ^ b[6] ^ b[7]
        b[4] = b[5] ^ b[6] ^ b[7]
        return b[1:]
    tr = cal['training']
    P = []
    for e in range(7):
        s = sorted(((sum((enc(n)[q] ^ x == o[e] for n, o in tr)), q, x) for q in range(7) for x in (0, 1)), reverse=True)
        P.append(s[0][1:])
    W_ = c['word_count']
    tag = {t['tag']: t['actual_plane'] for t in cal['plane_tags']}
    pl = {tag[t]: c['bits'][i * W_:(i + 1) * W_] for i, t in enumerate(c['planes'])}
    N = []
    for w in range(W_):
        b = [0] * 8
        for e, (q, x) in enumerate(P):
            b[q + 1] = int(pl[e][w]) ^ x
        s = 0
        for i in range(1, 8):
            if b[i]:
                s ^= i
        if s:
            b[s] ^= 1
        N.append(b[3] * 8 + b[5] * 4 + b[6] * 2 + b[7])
    D = bytes((N[i] * 16 + N[i + 1] for i in range(0, len(N), 2)))
    a1 = D[:-4].decode() + '|' + ','.join((str(q) for q, _ in P)) + '|' + ''.join((str(x) for _, x in P))
    j = R[1]['observations'][0]['json']
    G = defaultdict(lambda: defaultdict(set))
    for h in j['pages']:
        d = bytes.fromhex(h)
        if zlib.crc32(d[:-4]) == int.from_bytes(d[-4:], 'little'):
            G[d[:4], d[5]][d[4]].add(d[6:-4])
    FR = {}
    for (i, n), m in G.items():
        if len(m) < n:
            continue
        for t in itertools.product(*[m[k] for k in range(n)]):
            f = b''.join(t)
            if len(f) == 38 and zlib.crc32(f[:-4]) == int.from_bytes(f[-4:], 'little') and (hashlib.blake2s(f[:22], digest_size=12).digest() == f[22:34]):
                FR[f[22:34]] = f
    cur = bytes.fromhex(j['terminal'])
    o = []
    while cur in FR:
        f = FR[cur]
        o.append((int.from_bytes(f[:2], 'little'), f[14:22]))
        cur = f[2:14]
    a2 = b''.join((x[1] for x in o[::-1])).decode()
    return [a1, a2]


def s13(R):
    ob = R[0]['observations']
    card = ob[0]['json']
    sm = card['samples']
    n = card['size']
    pl = []
    for o in ob[1:]:
        d = base64.b64decode(o['base64'])
        b = []
        for i in range(0, len(d), 5):
            b += [d[i]] * int.from_bytes(d[i + 1:i + 5], 'little')
        pl.append(b)
    M = []
    for e in range(8):
        M.append(max(((sum((a >> q & 1 ^ x == b >> e & 1 for a, b in sm)), q, x) for q in range(8) for x in (0, 1))))
    out = bytearray(n)
    for e, (_, q, x) in enumerate(M):
        for i in range(n):
            out[i] |= (pl[e][i] ^ x) << q
    a1 = out[256:304].decode('latin1')
    j = R[1]['observations'][0]['json']
    P = j['modulus']
    rw = [(r['x'], *r['unordered_pair']) for r in j['rows'] if r['unordered_pair']]
    S = bw([(x, (a + b) % P) for x, a, b in rw], 8, 9, P)
    bad = sorted((x for x, a, b in rw if pev(S, x, P) != (a + b) % P))
    Q = bw([(x, a * b % P) for x, a, b in rw if x not in bad], 15, 0, P)
    i2 = pow(2, -1, P)
    H = [c * i2 % P for c in S]
    D = [(sum((H[i] * H[t - i] for i in range(8) if 0 <= t - i < 8)) - Q[t]) % P for t in range(15)]
    r = [0] * 8
    r[7] = sqrt_mod(D[14], P)
    iv = pow(2 * r[7], -1, P)
    for t in range(13, 6, -1):
        k = t - 7
        r[k] = (D[t] - sum((r[i] * r[t - i] for i in range(k + 1, 8) if k < t - i < 8))) * iv % P
    f = [(h + z) % P for h, z in zip(H, r)]
    g = [(h - z) % P for h, z in zip(H, r)]
    f, g = sorted((f, g))
    a2 = '|'.join((','.join(map(str, v)) for v in (f, g, bad)))
    return [a1, a2]


def s14(R):
    j = R[0]['observations'][0]['json']
    d = base64.b64decode(j['image'])
    G = {}
    i = 0
    while (i := d.find(b'\x9dSR', i)) >= 0:
        b = i + 3
        L = d[b + 22] if b + 22 < len(d) else 0
        e = b + 23 + L
        if e + 20 <= len(d):
            g = d[e:e + 16]
            if hashlib.sha256(d[b:e]).digest()[:16] == g and zlib.crc32(d[b:e + 16]) == int.from_bytes(d[e + 16:e + 20], 'big'):
                G[g] = (int.from_bytes(d[b:b + 2], 'big'), d[b + 6:b + 22], d[b + 23:e])
        i += 1
    cur = bytes.fromhex(j['terminal'])
    o = []
    while cur in G:
        o.append(G[cur])
        cur = G[cur][1]
    a1 = b''.join((x[2] for x in o[::-1])).decode()
    O = {o['name']: o for o in R[1]['observations']}
    c = O['card.json']['json']
    d = base64.b64decode(O['capture.bin']['base64'])
    s = sorted(((sum((m * x + b & 255 == y for x, y in c['calibration'])), m, b) for m in range(1, 256, 2) for b in range(256)), reverse=True)
    _, m, b = s[0]
    iv = pow(m, -1, 256)
    p = c['initial_feedback']
    out = bytearray()
    for v in d:
        out.append((v - b) * iv & 255 ^ p)
        p = v
    a2 = out[256:304].decode('latin1')
    return [a1, a2]


def s15(R):
    O = {o['name']: o['json'] for o in R[0]['observations']}
    c = O['binary-calibration.json']
    W0 = c['width']
    tr = c['traces']
    mx = c['max_faults_per_output_bit']
    main = next((v for o in O.values() for k, v in o.items() if isinstance(v, list) and k != 'traces'))
    par = lambda v: v.bit_count() & 1
    random.seed(3)
    n = len(tr)
    rows = []
    for e in range(W0):
        pts = [(x | 1 << W0, y >> e & 1) for x, y in tr]
        found = None
        for _ in range(100000):
            B = {}
            for i in random.sample(range(n), W0 + 6):
                x, y = pts[i]
                v = x | y << W0 + 1
                for hb in sorted(B, reverse=True):
                    if v >> hb & 1:
                        v ^= B[hb]
                lo = v & (1 << W0 + 1) - 1
                if lo:
                    B[lo.bit_length() - 1] = v
                elif v:
                    break
                if len(B) == W0 + 1:
                    break
            if len(B) < W0 + 1:
                continue
            m = 0
            for hb in sorted(B):
                v = B[hb]
                y = v >> W0 + 1 & 1
                y ^= par(v & (1 << hb) - 1 & m)
                m |= y << hb
            bad = sum((par(x & m) != y for x, y in pts))
            if bad <= mx:
                found = m
                break
        rows.append(found)
    M = [(rows[e] & (1 << W0) - 1, 1 << e, rows[e] >> W0 & 1) for e in range(W0)]
    A = [[m, 1 << e] for e, (m, _, k) in enumerate(M)]
    K = sum((k << e for e, (_, _, k) in enumerate(M)))
    for q in range(W0):
        r = next((i for i in range(q, W0) if A[i][0] >> q & 1))
        A[q], A[r] = (A[r], A[q])
        for i in range(W0):
            if i != q and A[i][0] >> q & 1:
                A[i][0] ^= A[q][0]
                A[i][1] ^= A[q][1]
    o = []
    for y in main:
        x = sum((par(A[q][1] & (y ^ K)) << q for q in range(W0)))
        assert sum(((par(x & (rows[e] & (1 << W0) - 1)) ^ rows[e] >> W0 & 1) << e for e in range(W0))) == y
        o.append('%05x' % x)
    a1 = ','.join(o)
    G = defaultdict(list)
    for ob in R[1]['observations']:
        if 'base64' in ob:
            d = base64.b64decode(ob['base64'])
            G[d[:10]].append((d[10], struct.unpack('>20H', d[11:51]), ob['name'].split('/')[1][:-4]))
    P = 257
    bad = []
    ch = {}
    for g, s in G.items():
        for z in itertools.combinations(range(len(s)), 8):
            V = [[pow(s[i][0], k, P) for k in range(8)] for i in z]
            co = [solvep(V, [s[i][1][c] for i in z], P)[0] for c in range(20)]
            b = [t for t in s if any((pev(co[c], t[0], P) != t[1][c] for c in range(20)))]
            if len(b) <= 2:
                break
        f = bytes((co[c][r] for r in range(8) for c in range(20)))
        bad += [t[2] for t in b]
        for iw in (1, 2, 4):
            L = f[iw]
            e = iw + 1 + L
            if zlib.crc32(f[:e]) == int.from_bytes(f[e:e + 4], 'big') and (not any(f[e + 4:])):
                ch[int.from_bytes(f[:iw], 'big')] = f[iw + 1:e].decode()
    a2 = ''.join((ch[i] for i in sorted(ch))) + '|' + ','.join(sorted(bad))
    return [a1, a2]


def s16(R):
    j = R[0]['observations'][0]['json']
    S = {}
    cf = 0
    for s, r, v in j['records']:
        f = v[-r:] + v[:-r] if r else v
        for i, x in enumerate(f):
            cf += S.setdefault((s + i) % 101, x) != x
    a1 = ','.join((str(S[i]) for i in j['indices']))
    j = R[1]['observations'][0]['json']
    G = defaultdict(list)
    C = {}
    for c, t, l in j['tie_points']:
        G[c].append((t, l))
    for c, p in G.items():
        p = sorted(set(p))
        best = (0,)
        for (x0, y0), (x1, y1), (x2, y2) in itertools.combinations(p, 3):
            if len({x0, x1, x2}) < 3:
                continue
            a = (Q(y2 - y0, x2 - x0) - Q(y1 - y0, x1 - x0)) / (x2 - x1)
            if a.denominator != 1 or a <= 0:
                continue
            b = Q(y1 - y0, x1 - x0) - a * (x0 + x1)
            if b.denominator != 1:
                continue
            a, b = (int(a), int(b))
            k = y0 - a * x0 * x0 - b * x0
            n = sum((a * x * x + b * x + k == y for x, y in p))
            if n > best[0]:
                best = (n, a, b, k)
        C[c] = best[1:]
    o = []
    for c, y in j['targets']:
        a, b, k = C[c]
        D = b * b - 4 * a * (k - y)
        r = isqrt(D)
        assert r * r == D
        z = {(-b + s * r) // (2 * a) for s in (1, -1) if (-b + s * r) % (2 * a) == 0 and 0 <= (-b + s * r) // (2 * a) < 100000}
        assert len(z) == 1
        o.append(z.pop())
    a2 = ','.join(map(str, o))
    return [a1, a2]


def s17(R):
    j = R[0]['observations'][0]['json']
    E = j['events']
    n = 24
    gk = next((k for k, v in j.items() if isinstance(v, list) and isinstance(v[0], dict)))
    pre = set(map(tuple, j['precedence']))
    ch = True
    while ch:
        new = {(a, d) for a, b in pre for c, d in pre if b == c} - pre
        ch = bool(new)
        pre |= new
    lo = {e: sum((b == e for a, b in pre)) for e in E}
    hi = {e: n - 1 - sum((a == e for a, b in pre)) for e in E}
    C = []
    for g in j[gk]:
        m = sorted(g['members'])
        L = []
        for p in itertools.product(*[range(lo[e], hi[e] + 1) for e in m]):
            if len(set(p)) == 4 and sum(p) == g['slot_sum'] and (sum(((i + 1) * x for i, x in enumerate(p))) == g['weighted']):
                q = dict(zip(m, p))
                if all((q[a] < q[b] for a, b in pre if a in q and b in q)):
                    L.append((sum((1 << x for x in p)), q))
        C.append(L)
    sol = set()

    def ok(q, r):
        for a in q:
            for b in r:
                if (a, b) in pre and q[a] > r[b]:
                    return False
                if (b, a) in pre and r[b] > q[a]:
                    return False
        return True

    def dfs(left, pl):
        if not left:
            s = ','.join(sorted(pl, key=pl.get))
            if zlib.crc32(s.encode()) == j['order_crc32']:
                sol.add(s)
            return
        i = min(range(len(left)), key=lambda i: len(left[i]))
        if not left[i]:
            return
        for mk, q in left[i]:
            nl = [[c for c in l if not c[0] & mk and ok(q, c[1])] for k, l in enumerate(left) if k != i]
            if all(nl):
                dfs(nl, {**pl, **q})
    dfs(C, {})
    a1 = sol.pop()
    j = R[1]['observations'][0]['json']
    P = 251
    best = (0,)
    for per in range(5, 11):
        for a in range(P):
            ct = [Counter() for _ in range(per)]
            for m, c in j['probes']:
                for i in range(1, len(m)):
                    ct[i % per][(c[i] - m[i] - a * c[i - 1]) % P] += 1
            s = sum((x.most_common(1)[0][1] for x in ct))
            if s > best[0]:
                best = (s, per, a, [x.most_common(1)[0][0] for x in ct])
    c0 = Counter(((c[0] - m[0]) % P for m, c in j['probes'])).most_common(2)
    _, per, a, k = best
    t = j['target']
    o = [(t[0] - c0[0][0]) % P] + [(t[i] - k[i % per] - a * t[i - 1]) % P for i in range(1, len(t))]
    a2 = bytes(o).decode('latin1')
    return [a1, a2]


def main(path):
    inner = outer(open(path, 'rb').read())
    print('inner pcap:', len(inner), 'bytes, sha ok')
    prev, arc = middle(inner)
    print('dispatch:', prev)
    for n in range(1, 18):
        R = recs(unlock(arc[n], n, prev))
        ans = globals()[f's{n}'](R)
        for r, a in zip(R, ans):
            want = r['observations'][0].get('json', {}).get('answer_sha256')
            assert want in (None, sha(a)), r['record']
            print(f'archive {n:2d}: {r["record"]}' + (' (sha ok)' if want else ''))
        prev = '\n'.join(ans)
    print(unlock(arc[18], 18, prev).decode())


if __name__ == '__main__':
    main(sys.argv[1])
