#!/usr/bin/env python3
"""Saint Mary's Circuit - BYPASS CTF

Usage: python3 "Saint Mary's Circuit.py" <challenge.vcd>

outer VCD -> token -> inner VCD -> dispatch -> 20 chained records -> flag
"""
import base64
import hashlib
import heapq
import hmac
import json
import random
import re
import sys
import zlib
from collections import Counter, defaultdict
from itertools import combinations, permutations

import numpy as np

random.seed(1)


# ---------------------------------------------------------------- helpers
def join(v):
    return ','.join(map(str, v))


def sha_ok(text, o):
    data = text if isinstance(text, bytes) else text.encode()
    assert hashlib.sha256(data).hexdigest() == o['answer_sha256']
    return data.decode()


def crc_ok(text, crc):
    assert zlib.crc32(text.encode()) == crc
    return text


def is_prime(n):
    return all(n % q for q in range(2, int(n ** .5) + 1))


def rref(M, p):
    """Solve an augmented system mod p -> (solution, consistent, free)."""
    M = [[v % p for v in m] for m in M]
    r, pc = 0, []
    for c in range(len(M[0]) - 1):
        t = next((i for i in range(r, len(M)) if M[i][c]), None)
        if t is None:
            continue
        M[r], M[t] = M[t], M[r]
        z = pow(M[r][c], -1, p)
        M[r] = [v * z % p for v in M[r]]
        for i in range(len(M)):
            if i != r and M[i][c]:
                z = M[i][c]
                M[i] = [(a - z * b) % p for a, b in zip(M[i], M[r])]
        pc.append(c)
        r += 1
        if r == len(M):
            break
    x = [0] * (len(M[0]) - 1)
    for i, c in enumerate(pc):
        x[c] = M[i][-1]
    return x, not any(m[-1] for m in M[r:]), len(x) - r


def trim(a):
    while a and a[-1] == 0:
        a.pop()
    return a


def poly_divmod(a, b, p):
    a = a[:]
    q = [0] * max(1, len(a) - len(b) + 1)
    i = pow(b[-1], -1, p)
    for k in range(len(a) - len(b), -1, -1):
        q[k] = a[k + len(b) - 1] * i % p
        for j, v in enumerate(b):
            a[k + j] = (a[k + j] - q[k] * v) % p
    return q, trim(a)


def poly_gcd(a, b, p):
    while b:
        a, b = b, poly_divmod(a, b, p)[1]
    i = pow(a[-1], -1, p)
    return [v * i % p for v in a]


def ev(a, x, p):
    r = 0
    for c in reversed(a):
        r = (r * x + c) % p
    return r


def fit(P, n, p):
    return rref([[pow(x, i, p) for i in range(n + 1)] + [y]
                 for x, y in P], p)[0]


def split_polys(R, d, nbad, p):
    """Two degree-d polynomials from unordered pairs with nbad bad rows."""
    while True:
        # f+g has degree d and is symmetric, so pair order is irrelevant
        s = fit([(x, a + b) for x, a, b in random.sample(R, d + 1)], d, p)
        bad = sorted(x for x, a, b in R if (ev(s, x, p) - a - b) % p)
        if len(bad) <= nbad:
            break
    G = [r for r in R if r[0] not in bad]
    q = fit([(x, a * b) for x, a, b in G[:2 * d + 1]], 2 * d, p)
    sq = [0] * (2 * d + 1)
    for i in range(d + 1):
        for j in range(d + 1):
            sq[i + j] += s[i] * s[j]
    # (f-g)^2 = (f+g)^2 - 4fg, then take the polynomial square root
    D = [(u - 4 * v) % p for u, v in zip(sq, q)]
    h = [0] * (d + 1)
    h[d] = next(v for v in range(p) if v * v % p == D[-1])
    iv = pow(2 * h[d], -1, p)
    for k in range(d - 1, -1, -1):
        h[k] = (D[d + k] - sum(h[i] * h[d + k - i]
                               for i in range(k + 1, d))) * iv % p
    i2 = pow(2, -1, p)
    F = sorted([[(a + b) * i2 % p for a, b in zip(s, h)],
                [(a - b) * i2 % p for a, b in zip(s, h)]])
    assert all({a, b} == {ev(F[0], x, p), ev(F[1], x, p)} for x, a, b in G)
    return F, bad


def field_bus(pairs, n):
    """Majority vote for a field permutation plus XOR masks."""
    P, K = [], []
    for e in range(n):
        v = Counter((i, x[i] ^ y[e]) for x, y in pairs for i in range(n))
        P.append(v.most_common(1)[0][0][0])
        K.append(v.most_common(1)[0][0][1])
    return P, K


def unbus(row, P, K):
    v = [0] * len(P)
    for e, b in enumerate(row):
        v[P[e]] = b ^ K[e]
    return v


# byte VM shared by records 2 and 20
VM_OPS = ['XOR', 'ADD', 'ROL', 'SWAP', 'MIX', 'MUL', 'XORMIX']


def vm_step(r, o, a, b):
    if o == 'XOR':
        r[a] ^= b
    elif o == 'ADD':
        r[a] = r[a] + b & 255
    elif o == 'ROL':
        b %= 8
        r[a] = (r[a] << b | r[a] >> (8 - b)) & 255
    elif o == 'SWAP':
        r[a], r[b] = r[b], r[a]
    elif o == 'MIX':
        r[a] = r[a] + r[b] & 255
    elif o == 'MUL':
        r[a] = r[a] * (b | 1) & 255
    else:
        r[a] ^= r[b]


def vm_back(r, o, a, b):
    if o == 'ADD':
        r[a] = r[a] - b & 255
    elif o == 'ROL':
        vm_step(r, o, a, -b % 8)
    elif o == 'MIX':
        r[a] = r[a] - r[b] & 255
    elif o == 'MUL':
        r[a] = r[a] * pow(b | 1, -1, 256) & 255
    else:
        vm_step(r, o, a, b)


def vm_solve(traces, prog, terminal, n):
    ops = sorted({i[0] for i in prog} | {i[0] for t in traces for i in t[1]})
    for pm in permutations(VM_OPS):
        m = dict(zip(ops, pm))
        if any(m[o] in ('SWAP', 'MIX', 'XORMIX') and y >= n
               for o, x, y in prog):
            continue
        P = [set(range(n)) for _ in range(n)]
        for before, ins, after in traces:
            r = list(before)
            for o, x, y in ins:
                vm_step(r, m[o], x, y)
            if sorted(r) != sorted(after):   # a permutation keeps the multiset
                break
            P = [{q for q in z if r[q] == after[i]} for i, z in enumerate(P)]
        else:
            break
    P = [z.pop() for z in P]
    r = [0] * n
    for i in range(n):
        r[P[i]] = terminal[i]
    for o, x, y in reversed(prog):
        vm_back(r, m[o], x, y)
    return bytes(r).hex(), P, ','.join(f'{o}:{m[o]}' for o in ops)


# ------------------------------------------------------------ record 1-20
def rec1(A, B):
    d = A['experiments.json']
    F = {'ADD': lambda a, b: a + b, 'SUB': lambda a, b: a - b,
         'MUL': lambda a, b: a * b, 'XOR': lambda a, b: a ^ b,
         'ROL': lambda a, b: a << b % 8 | a >> (8 - b % 8),
         'MIX': lambda a, b: 3 * a + 5 * b}

    def run(e, m):
        s = []
        for x in e:
            if isinstance(x, int):
                s.append(x)
            else:
                b, a = s.pop(), s.pop()
                s.append(F[m[x]](a, b) & 255)
        return s[-1]
    maps = [dict(zip(d['operators'], q)) for q in permutations(F)]
    m = min(maps, key=lambda m: sum(run(c['expression'], m) != c['result']
                                    for c in d['calibration']))
    msg = crc_ok(''.join(chr(run(e, m)) for e in d['program']), d['crc32'])
    a1 = msg + '|' + ','.join(f'{k}:{m[k]}' for k in sorted(m))

    T, b = B['impulse-calibration.json'], B['shuffled-ring.json']
    X = np.array([t[0] + [1] for t in T['trials']], float)
    y = np.array([t[1] for t in T['trials']], float)
    while True:                                       # RANSAC on the kernel
        s = random.sample(range(len(X)), 9)
        try:
            w = np.linalg.solve(X[s][:, 1:], y[s] - X[s][:, 0])
        except np.linalg.LinAlgError:
            continue
        w = np.array([1, *np.rint(w)])
        if (X @ w != y).sum() == T['faults']:
            break
    w = [int(v) for v in w]
    S = b['samples']
    for r in range(len(S)):
        h = list(b['history_oldest_first'])
        for v in S[r:] + S[:r]:
            c = v - w[9] - sum(w[i] * h[-i] for i in range(1, 9))
            if not 32 <= c < 127:
                break
            h.append(c)
        else:
            msg = ''.join(map(chr, h[8:]))
            if zlib.crc32(msg.encode()) == b['message_crc32']:
                return a1 + '\n' + msg + '|' + join(w)


def rec2(A, B):
    pr = A['program.json']
    tr = [(bytes.fromhex(t['before']), t['instructions'],
           bytes.fromhex(t['exported_after']))
          for t in A['calibration.json']['compound_traces']]
    r, P, ops = vm_solve(tr, pr['instructions'],
                         bytes.fromhex(pr['exported_terminal']), 20)
    o = B['observations.json']
    D = {(s, t): (i, n) for s, i, t, n in o['probes']}
    s, out = 0, ''
    for t in o['target']:
        i, s = D[s, t]
        out += str(i)
    return f'{r}|{join(P)}|{ops}\n{sha_ok(out, o)}'


def rec3(A, B):
    o, M = A['observations.json'], 65535

    def step(r, op, a, b):
        if op == 'XOR':
            r[a] ^= b
        elif op == 'ADD':
            r[a] = r[a] + b & M
        elif op == 'ROT':
            b %= 16
            r[a] = (r[a] << b | r[a] >> (16 - b)) & M
        elif op == 'SWAP':
            r[a], r[b] = r[b], r[a]
        elif op == 'MIX':
            r[a] = r[a] + r[b] & M
        elif op == 'MUL':
            r[a] = r[a] * (2 * b + 1) & M
        else:
            r[a] ^= r[b] & 0xfff0

    def back(r, op, a, b):
        if op == 'ADD':
            r[a] = r[a] - b & M
        elif op == 'ROT':
            step(r, op, a, -b % 16)
        elif op == 'MIX':
            r[a] = r[a] - r[b] & M
        elif op == 'MUL':
            r[a] = r[a] * pow(2 * b + 1, -1, 65536) & M
        else:
            step(r, op, a, b)
    ops = sorted({i[0] for i in o['program']})
    for q in permutations(['XOR', 'ADD', 'ROT', 'SWAP', 'MIX', 'MUL',
                           'ANDXOR']):
        m = dict(zip(ops, q))
        for b, ins, af in o['probes']:
            r = list(b)
            for k, x, y in ins:
                step(r, m[k], x, y)
            if r != af:
                break
        else:
            break
    r = list(o['terminal'])
    for k, x, y in reversed(o['program']):
        back(r, m[k], x, y)
    a1 = sha_ok(join(r), o)

    c = B['binary-calibration.json']
    rows = []
    for bit in range(20):            # Walsh-Hadamard gives the best parity
        v = np.zeros(1 << 20, np.int32)
        for x, y in c['traces']:
            v[x] += 1 - 2 * (y >> bit & 1)
        h = 1
        while h < len(v):
            w = v.reshape(-1, 2, h)
            s, d = w[:, 0] + w[:, 1], w[:, 0] - w[:, 1]
            w[:, 0], w[:, 1] = s, d
            h *= 2
        k = int(np.abs(v).argmax())
        rows.append((k, int(v[k] < 0)))

    def inv(y):
        M2 = [[k >> j & 1 for j in range(20)] + [(y >> i & 1) ^ c0]
              for i, (k, c0) in enumerate(rows)]
        return sum(b << i for i, b in enumerate(rref(M2, 2)[0]))
    return a1 + '\n' + ','.join(f'{inv(y):05x}' for y in c['capture'])


def rec4(A, B):
    o = A['observations.json']
    bits = lambda v: [v >> i & 1 for i in range(32)]
    X = np.array([bits(x) for x, y in o['probes']])
    Y = np.array([bits(y) for x, y in o['probes']])
    n, cand = len(X), []
    # XOR of two outputs cancels the common parity and leaves two inputs
    for i in range(1, 32):
        z, L = Y[:, i] ^ Y[:, 0], []
        for u in range(32):
            for v in range(u):
                s = int((z ^ X[:, u] ^ X[:, v]).sum())
                L.append((min(s, n - s), u, v, int(s > n / 2)))
        cand.append(min(L))
    p0 = set.intersection(*[{c[1], c[2]} for c in cand]).pop()
    P = [p0] + [c[1] if c[2] == p0 else c[2] for c in cand]
    K = np.array([0] + [c[3] for c in cand])
    maj = ((Y ^ X[:, P] ^ K).sum(1) > 16).astype(int)
    s = rref([list(map(int, x)) + [1, int(v)] for x, v in zip(X, maj)], 2)[0]
    Mx, out = np.eye(32, dtype=int)[P] ^ np.array(s[:32]), b''
    for t in o['target']:
        y = np.array(bits(t)) ^ K ^ s[32]
        x = rref([list(map(int, r)) + [int(v)] for r, v in zip(Mx, y)], 2)[0]
        out += sum(v << i for i, v in enumerate(x)).to_bytes(4, 'little')
    a1 = sha_ok(out, o)

    o = B['observations.json']
    ops = sorted({i[0] for i in o['program']})
    for q in permutations([3, 5, 7, 11]):
        m = dict(zip(ops, q))

        def run(r, ins, s):
            r = list(r)
            for k, a, b, c in ins:
                if r[b] % m[k] < r[c] % m[k]:
                    r[a] = r[a] + s * r[b] & 255
                else:
                    r[a] ^= r[c]
            return r
        if all(run(b, i, 1) == af for b, i, af in o['probes']):
            r = run(o['terminal'], o['program'][::-1], -1)
            return a1 + '\n' + sha_ok(bytes(r).hex(), o)


def rec5(A, B):
    c, k = A['capture.json'], A['codebook-calibration.json']

    def enc(n):
        b = [0] * 8
        b[3], b[5], b[6], b[7] = [n >> i & 1 for i in (3, 2, 1, 0)]
        b[1], b[2] = b[3] ^ b[5] ^ b[7], b[3] ^ b[6] ^ b[7]
        b[4] = b[5] ^ b[6] ^ b[7]
        return b[1:]
    P, Q = [], []
    for e in range(7):
        _, q, z = min((sum(enc(n)[q] ^ z != w[e] for n, w in k['training']),
                       q, z) for q in range(7) for z in (0, 1))
        P.append(q)
        Q.append(z)
    W, plane = c['word_count'], {}
    tag = {t['tag']: t['actual_plane'] for t in k['plane_tags']}
    for i, t in enumerate(c['planes']):
        plane[tag[t]] = c['bits'][i * W:i * W + W]
    N = []
    for i in range(W):
        b = [0] * 8
        for e in range(7):
            b[P[e] + 1] = int(plane[e][i]) ^ Q[e]
        s = 0
        for j in range(1, 8):
            s ^= j * b[j]
        if s:
            b[s] ^= 1
        N.append(b[3] * 8 + b[5] * 4 + b[6] * 2 + b[7])
    raw = bytes(N[i] * 16 + N[i + 1] for i in range(0, W, 2))
    msg = crc_ok(raw[:-4].decode(), int.from_bytes(raw[-4:], 'big'))
    a1 = f'{msg}|{join(P)}|' + ''.join(map(str, Q))

    d = B['automaton.json']
    T, E, O = d['transition_cost'], d['emission_cost'], d['observations']
    n = len(T)
    f = [0 if j == d['terminal'] else 9 ** 9 for j in range(n)]
    back = []
    for ob in reversed(O):           # backward Viterbi, smallest state on ties
        best = [min((T[i][j] + E[j][ob] + f[j], j) for j in range(n))
                for i in range(n)]
        f = [v for v, _ in best]
        back.append([j for _, j in best])
    s, path = d['start'], ''
    for bk in reversed(back):
        s = bk[s]
        path += d['states'][s]
    return f'{a1}\n{f[d["start"]]}|{path}'


def rec6(A, B):
    o = A['observations.json']
    r = [int(x) for x in o['terminal']]
    for i, j, c in reversed(o['operations']):
        r[i] -= c * r[j] ** 2
    a1 = sha_ok(join(r), o)
    o, R = B['observations.json'], []
    p = o['p']
    for e in range(6):
        best = (99,)
        for _ in range(600):
            w, ok, free = rref([x + [1, y[e]] for x, y in
                                random.sample(o['probes'], 7)], p)
            if ok and not free:
                best = min(best, (sum(
                    (sum(a * b for a, b in zip(w, x + [1])) - y[e]) % p != 0
                    for x, y in o['probes']), w))
        R.append(best[1])
    m = []
    for t in o['target']:
        m += rref([w[:6] + [t[i] - w[6]] for i, w in enumerate(R)], p)[0]
    return a1 + '\n' + sha_ok(bytes(m).rstrip(b'\0'), o)


def rec7(A, B):
    o, p, H = A['observations.json'], 251, []
    for P in range(5, 11):
        for a in range(p):
            V = defaultdict(Counter)
            for m, c in o['probes']:
                for i in range(len(m)):
                    prev = a * c[i - 1] if i else 0
                    V[i % P if i else 'z'][(c[i] - m[i] - prev) % p] += 1
            top = {k: v.most_common(1)[0] for k, v in V.items()}
            H.append((-sum(v[1] for v in top.values()), P, a,
                      {k: v[0] for k, v in top.items()}))
    _, P, a, K = min(H, key=lambda h: h[:3])
    t = o['target']
    a1 = sha_ok(bytes((t[i] - K[i % P if i else 'z'] -
                       (a * t[i - 1] if i else 0)) % p
                      for i in range(len(t))), o)

    o, G, m = B['observations.json'], defaultdict(list), {}
    p = o['p']
    for l, x, y in o['probes']:
        G[l].append((x, y))
    for l, g in G.items():
        best = (0,)
        for i, j in permutations(range(5), 2):
            for (x, y), (u, v) in combinations(g, 2):
                if x[j] == u[j]:
                    continue
                a = (y[i] - x[i] - v[i] + u[i]) * pow(x[j] - u[j], -1, p) % p
                if not a:
                    continue
                b = (y[i] - x[i] - a * x[j]) % p
                best = max(best, (sum(
                    (X[q] + (a * X[j] + b if q == i else 0) - Y[q]) % p == 0
                    for X, Y in g for q in range(5)), i, j, a, b))
        m[l] = best[1:]
    r = list(o['terminal'])
    for l in reversed(o['program']):
        i, j, a, b = m[l]
        r[i] = (r[i] - a * r[j] - b) % p
    return a1 + '\n' + sha_ok(join(r), o)


def rec8(A, B):
    f = A['loom.json']
    W = f['width']
    M = (1 << W) - 1

    def rr(x, r):
        return (x >> r | x << (W - r)) & M

    def F(R, x):
        l, r, o = rr(x, W - 1), rr(x, 1), 0
        for k in range(8):
            if R >> k & 1:
                o |= ((l if k & 4 else ~l) & (x if k & 2 else ~x)
                      & (r if k & 1 else ~r))
        return o & M
    for R in range(256):
        rs = set(range(W))
        for c in f['calibration']:
            a, b = c['initial']
            for _ in range(c['steps']):
                a, b = b, a ^ F(R, b)
            rs = {r for r in rs if [rr(a, r), rr(b, r)] == c['exported']}
        if rs:
            break
    r = rs.pop()
    a, b = [rr(x, (W - r) % W) for x in f['exported_terminal']]
    for _ in range(f['main_steps']):
        a, b = b ^ F(R, a), a
    # the answer wants the rotation as an integer left-rotate, hence W-r
    a1 = f'{R},{(W - r) % W},{a},{b}'

    c, q = B['calibration.json'], B['capture.json']
    p = c['modulus']
    perm = [Counter(l['canonical'].index(l['exported'][e])
                    for l in c['channel_labels']
                    if l['exported'][e] in l['canonical']
                    ).most_common(1)[0][0] for e in range(6)]

    def can(e):
        o = [0] * 6
        for i in range(6):
            o[perm[i]] = e[i]
        return o
    S = [(s['id'], s['stimulus'] + [1], can(s['exported']))
         for s in c['samples']]
    while True:
        sm = random.sample(S, 7)
        sol = [rref([x + [y[j]] for _, x, y in sm], p) for j in range(6)]
        if sol[0][2]:
            continue
        X = [s[0] for s in sol]
        bad = [i for i, x, y in S if any(
            (sum(u * v for u, v in zip(X[j], x)) - y[j]) % p
            for j in range(6))]
        if len(bad) == c['sample_faults']:
            break
    prev, m = q['initial_feedback'], []
    for blk in q['blocks']:
        y = can(blk)
        v = rref([X[j][:6] + [y[j] - X[j][6]] for j in range(6)], p)[0]
        m += [(v[i] - prev[i]) % p for i in range(6)]
        prev = y
    msg = crc_ok(''.join(q['alphabet'][x] for x in m), q['crc32'])
    return f'{a1}\n{msg}|{",".join(sorted(bad))}'


def rec9(A, B):
    o, out = A['observations.json'], b''
    P, K = field_bus(o['probes'], 7)
    for r in o['target']:
        e0 = r.index(None)
        v = unbus([K[e] if b is None else b for e, b in enumerate(r)], P, K)
        x = 0
        for b in v:                  # the seven bytes XOR to zero
            x ^= b
        v[P[e0]] = x
        out += bytes(v[:6])
    a1 = sha_ok(out, o)
    o = B['observations.json']
    P, K = field_bus(o['assembly'], 4)
    prog = [unbus(q, P, K) for q in o['program']]
    tr = [(b, [unbus(q, P, K) for q in i], a) for b, i, a in o['traces']]
    ops = sorted({q[0] for q in prog})

    def step(r, k, a, b, c, s=1):
        if k == 'X':
            r[a] ^= r[b] ^ r[c]
        elif k == 'A':
            r[a] = r[a] + s * (r[b] - r[c]) & 255
        elif k == 'R':
            n = s * r[b] % 8
            r[a] = (r[a] << n | r[a] >> (8 - n)) & 255
        else:
            r[a], r[b] = r[b], r[a]
    for q in permutations('XARS'):
        m = dict(zip(ops, q))
        for b, ins, af in tr:
            r = list(b)
            for i in ins:
                step(r, m[i[0]], *i[1:])
            if r != af:
                break
        else:
            break
    r = list(o['terminal'])
    for i in reversed(prog):
        step(r, m[i[0]], *i[1:], -1)
    return a1 + '\n' + sha_ok(bytes(r).hex(), o)


def rec10(A, B):
    o = B['observations.json']
    p, best = o['p'], (0,)
    for u, v in combinations(o['probes'], 2):
        d = (u[0] * v[1] - u[1] * v[0]) % p
        if d:
            i = pow(d, -1, p)
            a = (u[2] * v[1] - u[1] * v[2]) * i % p
            b = (u[0] * v[2] - u[2] * v[0]) * i % p
            best = max(best, (sum((a * x + b * y - z) % p == 0
                                  for x, y, z in o['probes']), a, b))
    _, a, b = best
    s = o['terminal']
    for u in reversed(o['inputs']):
        s = (s - b * u) * pow(a, -1, p) % p
    a2 = sha_ok(str(s), o)

    t = A['telegraph.json']
    T, PL = t['transmitted_bits'], t['partial_lengths']
    miss = sorted(k for k in PL if PL[k] is None)
    idx = [i for l in range(t['lanes'])
           for i in range(l, len(T), t['lanes'])]
    bur = [[(s, L) for L in t['burst_lengths']
            for s in range(w[0], w[1] - L + 1)] for w in t['burst_windows']]
    raws = []
    for x in bur[0]:
        for y in bur[1]:
            z = [int(c) for c in T]
            for s, L in (x, y):
                for i in range(s, s + L):
                    z[i] ^= 1
            r = [0] * len(T)
            for i, c in zip(idx, z):
                r[i] = c
            raws.append((x, y, r))
    for q in sorted(set(permutations(t['erased_length_multiset']))):
        L = {**PL, **dict(zip(miss, q))}
        code, last, D = 0, 0, {}
        for l, c in sorted((v, k) for k, v in L.items()):
            code <<= l - last
            last = l
            D[l, code] = c
            code += 1
        for x, y, r in raws:
            out, v, l = [], 0, 0
            for c in r:
                v, l = v * 2 + c, l + 1
                if (l, v) in D:
                    out.append(D[l, v])
                    v = l = 0
                elif l > 9:
                    break
            msg = ''.join(out)
            if (l == 0 and len(msg) == t['plaintext_length']
                    and zlib.crc32(msg.encode()) == t['crc32']):
                return (f'{msg}|{x[0]}:{x[1]},{y[0]}:{y[1]}|' +
                        ','.join(f'{k}:{L[k]}' for k in miss) + '\n' + a2)


def rec11(A, B):
    f = A['fractional.json']
    p, n, d, e = (f[k] for k in ('prime', 'numerator_degree',
                                 'denominator_degree', 'faults'))
    # Berlekamp-Welch: N*E = y*D*E with E the error locator
    M = [[pow(x, i, p) for i in range(n + e + 1)] +
         [-y * pow(x, i, p) for i in range(d + e)] +
         [y * pow(x, d + e, p)] for x, y in f['rows']]
    x = rref(M, p)[0]
    N, D = trim(x[:n + e + 1]), x[n + e + 1:] + [1]
    g = poly_gcd(N, D, p)
    N, D = poly_divmod(N, g, p)[0], poly_divmod(D, g, p)[0]
    bad = sorted(x for x, y in f['rows']
                 if ev(N, x, p) != y * ev(D, x, p) % p)
    assert len(bad) == e
    a1 = f'{join(N)}|{join(D)}|{join(bad)}'

    f = B['recurrence.json']
    p, k, best = f['modulus'], f['order'], (999,)
    E = [(t[:k][::-1], t[k]) for t in f['traces']]
    for _ in range(500):
        w = rref([a + [b] for a, b in random.sample(E, k)], p)[0]
        best = min(best, (sum(sum(u * v for u, v in zip(w, a)) % p != c
                              for a, c in E), w))
    w, s = best[1], list(f['terminal_seed'])
    for _ in range(f['forecast_count']):
        s.append(sum(w[i] * s[-1 - i] for i in range(k)) % p)
    return f'{a1}\n{join(w)}|{join(s[k:])}'


def rec12(A, B):
    c, K, cfg = A['capture.json'], A['known-experiments.json'], []
    par = lambda x: bin(x).count('1') & 1
    for ch in range(3):
        L = []
        for m in range(1, 32):
            for pol in (0, 1):
                e = 0
                for t in K['training']:
                    h = 0
                    for i, b in enumerate(t['input']):
                        x = h << 1 | int(b)
                        h = x & 15
                        e += (par(x & m) ^ pol) != int(t['output'][3*i + ch])
                L.append((e, m, pol))
        cfg.append(min(L)[1:])
    E, INF = c['encoded'], 10 ** 9
    cost, bk = [0] + [INF] * 15, []
    for i in range(len(E) // 3):
        r = [int(z) for z in E[3 * i:3 * i + 3]]
        nc = [(INF, 0, 0)] * 16
        for h in range(16):
            for b in (0, 1):
                x = h << 1 | b
                v = cost[h] + sum((par(x & m) ^ q) != z
                                  for (m, q), z in zip(cfg, r))
                nc[x & 15] = min(nc[x & 15], (v, h, b))
        cost = [q[0] for q in nc]
        bk.append(nc)
    s, bits = 0, []
    for q in reversed(bk):
        bits.append(q[s][2])
        s = q[s][1]
    bits = ''.join(map(str, bits[::-1]))
    raw = bytes(int(bits[8 * i:8 * i + 8], 2)
                for i in range(c['payload_bytes']))
    msg = crc_ok(raw[:-4].decode(), int.from_bytes(raw[-4:], 'big'))
    a1 = (f'{msg}|{join(m for m, _ in cfg)}|' +
          ''.join(str(q) for _, q in cfg))

    f = B['sensor.json']
    I, R = f['impulses'], f['readings']
    g = lambda b: np.arange(b[0], b[1] + 1, dtype=np.int64)
    X0, V0, D = [z.ravel() for z in np.meshgrid(
        g(f['initial_x_bounds']), g(f['initial_v_bounds']),
        g(f['divisors']), indexing='ij')]
    x, v = X0.copy(), V0.copy()
    for i in I:                      # all starting states at once
        v += i - x // D
        x += v
    lo, hi = f['final_velocity_bounds']
    S = []
    for q in np.where((x == f['final_position']) & (v >= lo) & (v <= hi))[0]:
        px, pv, d = int(X0[q]), int(V0[q]), int(D[q])
        a, H = (px, pv, d), []
        for i in I:
            pv += i - px // d
            px += pv
            H.append(px)
        for k in range(f['clock_shifts'][0], f['clock_shifts'][1] + 1):
            U = [r for r in R if 0 <= r['tick'] + k < len(H)]
            for G in f['gain_options']:
                w, n = Counter(r['sensor'] - G * H[r['tick'] + k]
                               for r in U).most_common(1)[0]
                S.append((n, (*a, pv, k, G, w), H))
    n, z, H = max(S, key=lambda s: s[0])
    k, G, w = z[4:]
    bad = sorted(r['tick'] for r in R
                 if r['sensor'] != G * H[r['tick'] + k] + w)
    assert len(bad) == f['corrupt_count']
    return f'{a1}\n{join(z)}|{join(bad)}'


def rec13(A, B):
    o, n = A['observations.json'], 17
    p = o['p']

    def dec(x, y):
        return tuple(rref([[x[(i - j) % n] for j in range(n)] + [y[i]]
                           for i in range(n)], p)[0])
    k = Counter(dec(x, y) for x, y in o['probes']).most_common(1)[0][0]
    a1 = sha_ok(b''.join(bytes(dec(k, t)) for t in o['target'])
                .rstrip(b'\0'), o)
    o = B['observations.json']
    P = [min((sum((x >> i ^ y >> e ^ z) & 1 for x, y in o['probes']), i, z)
             for i in range(32) for z in (0, 1)) for e in range(32)]
    return a1 + '\n' + sha_ok(b''.join(
        sum(((t >> e & 1) ^ P[e][2]) << P[e][1]
            for e in range(32)).to_bytes(4, 'little')
        for t in o['target']), o)


def rec14(A, B):
    f = A['labyrinth.json']
    R, TL = f['rows'], f['time_limit']
    S = next((r, q.index('S')) for r, q in enumerate(R) if 'S' in q)
    MV = [('D', 1, 0), ('L', 0, -1), ('R', 0, 1), ('U', -1, 0)]

    def nb(s):
        r, c, k, d, w = s
        for m, dr, dc in MV:
            a, b = r + dr, c + dc
            z = R[a][b]
            K, D, X, cost, q = k, d, w, 1, 0
            if z == '#':
                continue
            if z in 'abc':
                K |= 1 << 'abc'.index(z)
            elif z in 'ABC':
                i = 1 << 'ABC'.index(z)
                if not D & i:
                    if not K & i:
                        continue
                    D |= i
            elif z in '1234':
                X ^= 1 << int(z) - 1
            elif z == '!' and w != 15 or z == '%' and w & 5 != 5:
                continue
            elif z == '?':
                q = 1
            elif z == '~':
                cost = 3
            elif z == 'X' and (k, d, w) != (7, 7, 15):
                continue
            yield m, (a, b, K, D, X), cost, q
    s0 = (*S, 0, 0, 0)
    E, h, pred, goal = {s0: 0}, [(0, s0)], defaultdict(list), None
    while h:                         # earliest arrival per state
        t, s = heapq.heappop(h)
        if t > E[s]:
            continue
        if R[s[0]][s[1]] == 'X':
            goal = goal or (t, s)
            continue
        for m, n, c, q in nb(s):
            pred[n].append((s, c, q))
            a = t + c
            while q and a % 5 > 1:
                a += 1
            if a <= TL and a < E.get(n, 999):
                E[n] = a
                heapq.heappush(h, (a, n))
    T, g = goal
    L, h = {g: T}, [(-T, g)]
    while h:                         # latest time that still reaches X at T
        t, s = heapq.heappop(h)
        t = -t
        if t < L[s]:
            continue
        for u, c, q in pred[s]:
            a = t
            while q and a % 5 > 1:
                a -= 1
            a -= c
            if a >= E[u] and a > L.get(u, -1):
                L[u] = a
                heapq.heappush(h, (-a, u))
    s, t, path = s0, 0, ''
    while s != g:                    # greedy gives the smallest string
        for m, n, c, q in nb(s):
            if (not q or (t + c) % 5 < 2) and t + c <= L.get(n, -1):
                path, s, t = path + m, n, t + c
                break
        else:
            path, t = path + 'W', t + 1

    f = B['parity-card.json']
    n, K = f['width'] ** 2, {int(k): v for k, v in f['known'].items()}
    miss = [i for i in range(n) if i not in K]
    M = []
    for q in f['parities']:
        cells = set(q['cells'])
        M.append([int(i in cells) for i in miss] +
                 [q['parity'] ^ sum(K.get(i, 0) for i in cells) & 1])
    K.update(zip(miss, rref(M, 2)[0]))
    grid = crc_ok(''.join(str(K[i]) for i in range(n)), f['checksum'])
    return f'{T}|{path}\n{grid}'


def rec15(A, B):
    f, p = A['projection.json'], 65537
    base = [[int(i // 6 == r) for i in range(36)] + [f['row_totals'][r]]
            for r in range(6)]
    base += [[int(i % 6 == c) for i in range(36)] + [f['column_totals'][c]]
             for c in range(6)]
    M = f['measurements']
    rows = [m['mask'] + [m['reading']] for m in M]
    while True:
        x, ok, _ = rref(base + random.sample(rows, 25), p)
        if ok and max(x) <= f['max_cell']:
            bad = [m['id'] for m in M if sum(
                a * b for a, b in zip(m['mask'], x)) != m['reading']]
            if len(bad) == f['faults']:
                break
    a1 = ''.join(map(str, x)) + '|' + ','.join(sorted(bad))
    f = B['paired-shares.json']
    R = [(r['x'], *r['unordered_pair']) for r in f['rows']
         if r['unordered_pair']]
    F, bad = split_polys(R, f['degree_each'], f['bad_pairs'], f['modulus'])
    return f'{a1}\n{join(F[0])}|{join(F[1])}|{join(bad)}'


def rec16(A, B):
    f = A['logic-samples.json']
    X, tab = f['examples'], [0] * 256
    MM = [int(''.join(map(str, [1] + [x >> i & 1 for i in range(8)] +
                          [(x >> i) & (x >> j) & 1
                           for i, j in combinations(range(8), 2)])), 2)
          for x in range(256)]

    def solve(P):                    # 37 ANF coefficients over GF(2)
        piv = {}
        for r in P:
            for c, q in piv.items():
                if r >> c & 1:
                    r ^= q
            m = r >> 1
            if not m:
                if r:
                    return None
                continue
            c = m.bit_length()
            for a in piv:
                if piv[a] >> c & 1:
                    piv[a] ^= r
            piv[c] = r
        if len(piv) == 37:
            return sum((q & 1) << (c - 1) for c, q in piv.items())
    for b in range(8):
        while True:
            w = solve([MM[x] << 1 | (y >> b & 1)
                       for x, y in random.sample(X, 45)])
            if w is not None and sum(
                    (bin(MM[x] & w).count('1') & 1) != (y >> b & 1)
                    for x, y in X) < 30:
                break
        for x in range(256):
            tab[x] |= (bin(MM[x] & w).count('1') & 1) << b
    inv = {y: x for x, y in enumerate(tab)}
    msg = crc_ok(''.join(chr(inv[c]) for c in f['ciphertext']), f['crc32'])

    o, G, m = B['observations.json'], defaultdict(list), {}
    p = o['p']
    for l, x, y in o['probes']:
        G[l].append((x, y))
    for l, g in G.items():
        best = (0,)
        for (x, y), (u, v) in combinations(g, 2):
            if x != u:
                a = (y - v) * pow(x - u, -1, p) % p
                b = (y - a * x) % p
                best = max(best, (sum((a * s + b - t) % p == 0
                                      for s, t in g), a, b))
        m[l] = best[1:]
    s = o['terminal']
    for l in reversed(o['program']):
        a, b = m[l]
        s = (s - b) * pow(a, -1, p) % p
    return f'{msg}|{bytes(tab).hex()}\n{sha_ok(str(s), o)}'


def rec17(A, B):
    o, E = A['observations.json'], [1]
    for _ in range(254):             # powers of the generator 3
        w = E[-1] << 1 ^ E[-1]
        E.append(w ^ 0x11b if w > 255 else w)
    Lg = {v: i for i, v in enumerate(E)}
    T = [[E[(Lg[a] + Lg[b]) % 255] if a and b else 0 for b in range(256)]
         for a in range(256)]

    def solve(M):
        n = len(M)
        M = [list(r) for r in M]
        for c in range(n):
            t = next((i for i in range(c, n) if M[i][c]), None)
            if t is None:
                return None
            M[c], M[t] = M[t], M[c]
            z = T[E[-Lg[M[c][c]] % 255]]
            M[c] = [z[v] for v in M[c]]
            for i in range(n):
                if i != c and M[i][c]:
                    z = T[M[i][c]]
                    M[i] = [a ^ z[b] for a, b in zip(M[i], M[c])]
        return [r[-1] for r in M]

    def app(w, x):
        s = 0
        for a, b in zip(w, x):
            s ^= T[a][b]
        return s
    P, W = o['probes'], []
    for e in range(7):
        best = (99,)
        for _ in range(400):
            w = solve([x + [1, y[e]] for x, y in random.sample(P, 8)])
            if w:
                best = min(best, (sum(app(w, x + [1]) != y[e]
                                      for x, y in P), w))
        W.append(best[1])
    a1 = sha_ok(b''.join(bytes(solve(
        [w[:7] + [t[i] ^ w[7]] for i, w in enumerate(W)]))
        for t in o['target']).rstrip(b'\0'), o)

    f, D = B['phase-mesh.json'], {}
    p, N = f['modulus'], f['nodes']
    for r in f['readings']:
        D[r['a'], r['b']] = r['delta']
        D[r['b'], r['a']] = -r['delta'] % p
    a0, v0 = f['anchor']
    ph = {a0: v0}
    for n in N:                      # vote over every two-hop path
        if n != a0:
            ph[n] = (v0 + Counter((D[a0, m] + D[m, n]) % p for m in N
                                  if m not in (a0, n)
                                  ).most_common(1)[0][0]) % p
    bad = sorted(r['id'] for r in f['readings']
                 if (ph[r['b']] - ph[r['a']] - r['delta']) % p)
    assert len(bad) == f['faults']
    return f'{a1}\n{join(ph[n] for n in N)}|{",".join(bad)}'


def rec18(A, B):
    o, best = A['observations.json'], (-1,)
    p = o['p']
    X = np.array([q[0] for q in o['probes']])
    Y = np.array([q[1] for q in o['probes']])
    for a in range(1, p):
        b, S = np.meshgrid(np.arange(1, p), np.arange(p), indexing='ij')
        b, s = b[..., None], np.repeat(S[..., None], len(X), 2)
        sc = np.zeros(S.shape, int)
        for i in range(4):
            y = (a * X[:, i] + b + s) % p
            sc += (y == Y[:, i]).sum(2)
            s = (3 * s + 5 * X[:, i] + y) % p
        k = np.unravel_index(sc.argmax(), sc.shape)
        best = max(best, (int(sc[k]), a, int(k[0]) + 1, int(k[1])))
    _, a, b, s = best
    out = []
    for y in o['target']:
        x = (y - b - s) * pow(a, -1, p) % p
        out.append(x)
        s = (3 * s + 5 * x + y) % p
    a1 = sha_ok(bytes(out).rstrip(b'\0'), o)

    def wav(n):
        raw = base64.b64decode(B[n]['base64'])
        return np.frombuffer(raw[44:], '<i2').astype(float)
    T, R, c = wav('training.wav'), wav('recording.wav'), \
        B['terminal-card.json']
    F, AL = np.array(c['nominal_frequency_candidates']), c['alphabet']
    n = len(T) // 32
    f = n / c['nominal_training_samples']      # 624/640 = 0.975

    def pre(x):                      # prefix sums: any window in O(1)
        t = np.arange(len(x))[:, None] / 8000
        return np.vstack([np.zeros((1, len(F))), np.cumsum(
            x[:, None] * np.exp(-2j * np.pi * F / f * t), 0)])
    en, code = np.abs(np.diff(pre(T)[::n], axis=0)), {}
    for i, ch in enumerate(c['training_symbols']):
        code[ch] = sorted(np.argsort(-en[i])[:2])
    lo = np.array([code[x][0] for x in AL])
    hi = np.array([code[x][1] for x in AL])
    Q, sy, res = pre(R), [AL.index(x) for x in c['sync']], []
    ns = len(sy) + c['payload_symbols'] + 7
    for dl in c['actual_duration_delta_candidates']:
        for short in range(400, 900):
            for ph in (0, 1):
                du = [short + dl * ((i + ph) % 2) for i in range(ns)]
                e = np.concatenate([[0], np.cumsum(du)])
                st = np.arange(0, 601, 8)
                st = st[st + e[-1] <= len(R)]
                if not len(st):
                    continue
                sc = 0
                for i, z in enumerate(sy):
                    w = np.abs(Q[st + e[i + 1]] - Q[st + e[i]])
                    sc = sc + (w[:, lo[z]] + w[:, hi[z]]) / np.sqrt(du[i])
                k = int(sc.argmax())
                res.append((float(sc[k]), int(st[k]), e))
    res.sort(key=lambda r: -r[0])
    for _, st, e in res[:150]:
        w = np.abs(np.diff(Q[st + e], axis=0))
        m = ''.join(AL[i] for i in (w[:, lo] + w[:, hi]).argmax(1))
        v = 0
        for ch in m[70:]:
            v = v * 32 + AL.index(ch)
        if m[:6] == c['sync'] and v == zlib.crc32(m[6:70].encode()):
            return f'{a1}\n{m[6:70]}|' + ','.join(
                f'{F[code[x][0]]}/{F[code[x][1]]}' for x in AL)


def rec19(A, B):
    f, p, Adj = A['network.json'], 65537, {}
    N = f['nodes']
    n = len(N)
    P = [Counter(a.index(b[e]) for a, b in f['label_calibration']
                 if b[e] in a).most_common(1)[0][0] for e in range(n)]
    T = f['probe_tests']
    for e in range(n):               # each adjacency row must be 0/1
        while True:
            w, ok, _ = rref([t['probe'] + [t['measured'][e]]
                             for t in random.sample(T, 26)], p)
            if ok and max(w) <= 1:
                break
        Adj[P[e]] = w
    assert all(Adj[i][j] == Adj[j][i] for i in range(n) for j in range(n))
    a1 = ','.join(f'{N[i]}>{N[j]}' for i in range(n)
                  for j in range(i + 1, n) if Adj[i][j]) + '|' + join(P)

    c, r = B['compound-traces.json'], B['recording.json']
    Q, I, tr = c['states'], c['input_symbols'], c['traces']
    O = {(t['start'], t['inputs'][0]): t['outputs'][0] for t in tr}
    nx = defaultdict(Counter)
    for t in tr:                     # vote for next state via 2nd output
        k = t['start'], t['inputs'][0]
        for q in Q:
            if len(t['inputs']) == 1:
                nx[k][q] += 10 * (t['end'] == q)
            else:
                nx[k][q] += O[q, t['inputs'][1]] == t['outputs'][1]
    nx = {k: v.most_common(1)[0][0] for k, v in nx.items()}
    s, m = r['initial'], ''
    for y in r['encoded']:
        i = next(i for i in I if O[s, i] == y)
        m += i
        s = nx[s, i]
    assert s == r['terminal']
    ser = '\n'.join(f'{q},{i},{O[q, i]},{nx[q, i]}' for q in Q for i in I)
    return (f'{a1}\n{crc_ok(m, r["crc32"])}|' +
            hashlib.sha256(ser.encode()).hexdigest())


def rec20(A, B):
    b, f = A['bench.json'], A['mirrors.json']
    lo, hi = b['prime_interval']
    p = min((sum((x * y + c - r) % q != 0
                 for x, y, c, r in b['register_tests']), q)
            for q in range(lo, hi + 1) if is_prime(q))[1]
    TC, best = b['tag_calibration'], (99,)
    for (x, y), (u, v) in combinations(TC, 2):
        g = (y - v) * pow(x - u, -1, p) % p
        h = (y - g * x) % p
        best = min(best, (sum((g * s + h - t) % p != 0 for s, t in TC), g, h))
    _, g, h = best
    R = [((r['tag'] - h) * pow(g, -1, p) % p, *r['pair']) for r in f['rows']]
    F, bad = split_polys(R, f['degree'], f['corrupted_pairs'], p)
    a1 = f'{p},{g},{h}|{join(F[0])}|{join(F[1])}|{join(bad)}'

    fx, tr = B['assembler-fixtures.json'], B['compound-traces.json']
    S, K = field_bus([(t['logical'], bytes.fromhex(t['packed']))
                      for t in fx['fixtures']], 3)

    def unpack(z):
        return [unbus(z[i:i + 3], S, K) for i in range(0, len(z), 3)]
    traces = [(bytes.fromhex(t['before']),
               unpack(bytes.fromhex(t['packed_stream'])),
               bytes.fromhex(t['exported_after'])) for t in tr['traces']]
    r, P, ops = vm_solve(
        traces, unpack(base64.b64decode(B['program.bin']['base64'])),
        bytes.fromhex(B['terminal.json']['exported']), tr['registers'])
    return f'{a1}\n{r}|{join(S)}|{join(K)}|{join(P)}|{ops}'


# ---------------------------------------------------------- outer capture
def solve_outer(t):
    cfg = json.loads(re.search(r'\$comment CONFIG9 (.*?) \$end', t)[1])
    # CONFIG9 also contains the word SEALED9, so anchor on $comment
    sealed = re.search(r'\$comment SEALED9 (\S+) \$end', t)
    ct, body = base64.b64decode(sealed[1]), t[sealed.end():]
    edge = {m['module']: m['active_edge'] for m in cfg['modules']}
    st, old = {}, None
    train, data = defaultdict(list), defaultdict(list)
    for block in re.split(r'^#', body, flags=re.M)[1:]:
        for l in block.split('\n')[1:]:
            if l[:1] == 'b':
                v, k = l[1:].split()
                st[k] = v
            elif l:
                st[l[1:]] = l[0]
        clk = st['!']
        if old and clk != old and st['"'] == '1':
            m = int(st['$'], 2)
            if edge.get(m) == ('rising' if clk == '1' else 'falling'):
                (train if st['#'] == '1' else data)[m].append(
                    (int(st['%'], 2), int(st['&'], 2)))
        old = clk
    token = b''
    for m in cfg['modules']:
        i = m['module']
        W = [b for _, b in train[i]]
        mask, col = W[0], [W[1 + k] ^ W[0] for k in range(12)]

        def wire(w):
            r = mask
            for k in range(12):
                if w >> k & 1:
                    r ^= col[k]
            return r
        assert [wire(x) for x in m['training_words']] == W
        inv, D = {wire(w): w for w in range(4096)}, {}
        for g, b in data[i]:
            s = 0
            while g:                 # Gray code -> sequence number
                s ^= g
                g >>= 1
            w, syn = inv[b], 0
            for q in range(12):
                if w >> q & 1:
                    syn ^= q + 1
            if syn:
                w ^= 1 << (syn - 1)
            D[(s - m['start_sequence']) % 256] = sum(
                (w >> (q - 1) & 1) << k
                for k, q in enumerate([3, 5, 6, 7, 9, 10, 11, 12]))
        prev = 0
        for k in range(m['data_count']):
            prev ^= D[k]
            token += bytes([prev])
    token = token.hex()
    print('[+] token   ', token[:32] + '...', len(token), 'chars')
    a = cfg['archive']
    key = hashlib.sha256(token.encode()).digest()
    nonce = bytes.fromhex(a['nonce'])
    ks = b''.join(hmac.new(key, nonce + c.to_bytes(4, 'big'),
                           hashlib.sha256).digest()
                  for c in range(len(ct) // 32 + 1))
    inner = zlib.decompress(bytes(x ^ y for x, y in zip(ct, ks)))
    assert hashlib.sha256(inner).hexdigest() == a['sha256']
    print('[+] inner   ', len(inner), 'bytes, sha256 ok')
    return inner.decode()


# ---------------------------------------------------------- inner capture
def solve_inner(t):
    C = json.loads(re.search(r'CONTROL (.*?) \$end', t)[1])
    st, probe, disp, arc = {}, [], [], b''
    for l in t[t.index('$enddefinitions $end') + 20:].split('\n'):
        if l[:1] == 'b':
            v, k = l[1:].split()
            st[k] = int(v, 2)
        elif l == '1A':
            if st['B'] == 0:
                probe.append((st['C'], st['D']))
            elif st['B'] == 1:
                disp.append(st['D'])
            else:
                arc += st['E'].to_bytes(32, 'big')
    arc = arc[:C['archive_bytes']]
    bus = [max((sum(((r >> l & 1) ^ x) == (b >> q & 1) for r, b in probe),
                l, x) for l in range(8) for x in (0, 1)) for q in range(8)]
    dispatch = bytes(sum(((b >> q & 1) ^ bus[q][2]) << bus[q][1]
                         for q in range(8)) for b in disp)
    assert zlib.crc32(dispatch) == C['anchor_crc32']
    recs, i = [], 0
    while i < len(arc):
        n = int.from_bytes(arc[i:i + 4], 'big')
        recs.append(arc[i + 4:i + 4 + n])
        i += 4 + n
    print('[+] dispatch', dispatch.decode())
    return dispatch.decode(), recs


def open_record(k, c, prev):
    s = hashlib.shake_256(b'QC' + k.to_bytes(4, 'big') +
                          prev.encode()).digest(len(c))
    return zlib.decompress(bytes(a ^ b for a, b in zip(c, s)))


def puzzles(p):
    assert p[:4] == b'FWR3'
    out, i = [], 4
    while i < len(p):
        n = int.from_bytes(p[i + 4:i + 8], 'big')
        if p[i:i + 4] == b'DATA':
            out.append({f['name']: f.get('json', f)
                        for f in json.loads(p[i + 8:i + 8 + n])})
        i += 8 + n
    return out


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1]) as fh:
        prev, recs = solve_inner(solve_outer(fh.read()))
    solvers = [rec1, rec2, rec3, rec4, rec5, rec6, rec7, rec8, rec9, rec10,
               rec11, rec12, rec13, rec14, rec15, rec16, rec17, rec18, rec19,
               rec20]
    for k, solver in enumerate(solvers, 1):
        prev = solver(*puzzles(open_record(k, recs[k - 1], prev)))
        digest = hashlib.sha256(prev.encode()).hexdigest()[:16]
        print(f'[+] record {k:2d} solved, answer sha256 {digest}', flush=True)
    print('[+] flag    ', open_record(21, recs[20], prev).decode())


if __name__ == '__main__':
    main()
