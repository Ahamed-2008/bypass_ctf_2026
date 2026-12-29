"""Seraphite Headcount solver.

Usage: python3 "Seraphite Headcount.py" Seraphite_Headcount.csv
"""
import base64
import csv
import hashlib
import hmac
import json
import random
import struct
import sys
import zlib
from collections import Counter
from fractions import Fraction as Fr
from functools import lru_cache
from itertools import combinations, permutations, product

import numpy as np
import sympy
from ortools.sat.python import cp_model
from scipy.optimize import linprog

csv.field_size_limit(1<<30)


# Group the CSV rows by kind; bodies are joined by their chunk number.
def load(path):
    census, pages, bodies, nb = {}, {}, {}, None
    for r in csv.DictReader(open(path, newline='')):
        k, i, d = r['kind'], r['index'], r['data']
        if k == 'census': census[int(i)] = json.loads(d)
        elif k == 'notebook': nb = json.loads(d)
        elif k == 'page': pages[int(i)] = json.loads(d)
        elif k == 'body':
            n, c = map(int, i.split(':')); bodies.setdefault(n, {})[c] = d
    return census, nb, pages, {n: ''.join(v[c] for c in sorted(v)) for n, v in bodies.items()}


# Census 0: one cell fixes the whole grid, so try 1..n in the corner.
def bunkroom(p):
    n = p['size']; out = []
    adj = {}
    for a,b,c,d,s in p['sums']:
        adj.setdefault((a,b),[]).append((c,d,s)); adj.setdefault((c,d),[]).append((a,b,s))
    for v in range(1, n+1):
        g = {(0,0): v}; st = [(0,0)]; ok = True
        while st:
            x = st.pop()
            for c,d,s in adj[x]:
                w = s - g[x]
                if (c,d) not in g: g[c,d] = w; st.append((c,d))
                elif g[c,d] != w: ok = False
        G = [[g[r,c] for c in range(n)] for r in range(n)]
        full = set(range(1, n+1))
        if ok and all(set(r)==full for r in G) and all(set(c)==full for c in zip(*G)): out.append(G)
    return out


# Census 1: every ordering checked against the distances.
def procession(p):
    return [list(o) for o in permutations(range(p['residents']))
            if all(o.index(b)-o.index(a)==d for a,b,d in p['offsets'])]


# Census 2: every bit vector checked against the group counts.
def witness(p):
    return [list(v) for v in product((0,1), repeat=p['witnesses'])
            if all(sum(v[i] for i in g)==k for g,k in p['counts'])]


# key = SHA256(previous answer || salt), HMAC-SHA256 counter keystream, zlib.
def decrypt(prev, salt, n, ct):
    key = hashlib.sha256(prev.encode()+salt).digest(); ks = b''; c = 0
    while len(ks) < len(ct):
        ks += hmac.new(key, struct.pack('>HI', n, c), hashlib.sha256).digest(); c += 1
    return zlib.decompress(bytes(a^b for a,b in zip(ct, ks)))


# Note 1: guess two fiducial IDs, solve z' = a*z + b, refit on the matches.
def plates(ev):
    cat, pl = ev['catalog.json'], ev['plate.json']
    ids = [s[0] for s in cat['stars']]
    X = np.array([complex(s[1], s[2]) for s in cat['stars']])
    D = np.array([complex(*d) for d in pl['detected_stars']])
    F = np.array([complex(*d) for d in pl['fiducials']])
    ci = [ids.index(c) for c in pl['possible_fiducial_ids']]
    lo, hi = pl['scale_bounds']; tol = pl['matching_tolerance']; sols = {}
    for refl in (0, 1):
        Z = X.conj() if refl else X
        for i in ci:
            for j in ci:
                if i == j: continue
                a = (F[1]-F[0])/(Z[j]-Z[i]); b = F[0]-a*Z[i]
                if not lo*.98 <= abs(a) <= hi*1.02: continue
                d = abs((a*Z[ci]+b)[:,None]-F)
                if (d.min(0) > 30).any(): continue
                src, dst = Z[[ci[k] for k in d.argmin(0)]], F
                for t in (30, 15, 8, tol, tol, tol):
                    A = np.c_[src, np.ones(len(src))]
                    a, b = np.linalg.lstsq(A, dst, rcond=None)[0]
                    m = abs((a*Z+b)[:,None]-D); fd = abs((a*Z[ci]+b)[:,None]-F)
                    st = [(k, m[:,k].argmin()) for k in range(len(D)) if m[:,k].min() <= t]
                    fs = [(k, ci[fd[:,k].argmin()]) for k in range(len(F)) if fd[:,k].min() <= t]
                    src = Z[[s for _,s in st]+[s for _,s in fs]]
                    dst = np.r_[D[[k for k,_ in st]], F[[k for k,_ in fs]]]
                    if len(src) < 3: break
                S = sorted({ids[s] for _,s in st}); FF = sorted({ids[s] for _,s in fs})
                if len(FF) == len(F): sols[','.join(S)+'|'+','.join(FF)] = (len(S), len(st), abs(a), refl)
    return sols


# Note 2: one placement variable per run, erased runs may take any length.
def nonogram(ev):
    c = next(iter(ev.values())); n = c['size']; m = cp_model.CpModel()
    g = [[m.NewBoolVar('') for _ in range(n)] for _ in range(n)]
    def line(cells, clue):
        runs = clue['runs']; prev = None
        cover = [[] for _ in range(n)]
        known = sum(r for r in runs if r); slack = clue['total']-known-(runs.count(None)-1)
        for r in runs:
            opts = []
            for L in ([r] if r else range(1, slack+1)):
                for s in range(n-L+1):
                    v = m.NewBoolVar(''); opts.append((v, s, L))
                    for k in range(s, s+L): cover[k].append(v)
            m.AddExactlyOne(v for v,_,_ in opts)
            if prev: m.Add(sum(v*s for v,s,_ in opts) >= sum(v*(s+L+1) for v,s,L in prev))
            prev = opts
        for k in range(n): m.Add(sum(cover[k]) == cells[k])
        m.Add(sum(cells) == clue['total'])
    for i in range(n):
        line(g[i], c['rows'][i]); line([g[r][i] for r in range(n)], c['columns'][i])
    h = n//2
    for q, (r0, c0) in enumerate(((0,0),(0,h),(h,0),(h,h))):
        m.Add(sum(g[r0+r][c0+k] for r in range(h) for k in range(h)) == c['quadrants'][q])
    m.Add(sum(g[i][i] for i in range(n)) == c['diagonals'][0])
    m.Add(sum(g[i][n-1-i] for i in range(n)) == c['diagonals'][1])
    out = []
    while len(out) < 2:
        s = cp_model.CpSolver(); s.parameters.num_workers = 8
        if s.Solve(m) not in (cp_model.OPTIMAL, cp_model.FEASIBLE): break
        out.append(''.join(str(s.Value(x)) for r in g for x in r))
        m.AddBoolOr(x.Not() if out[-1][i*n+j]=='1' else x for i,r in enumerate(g) for j,x in enumerate(r))
    return out


# Note 3: Latin square with cage sums, all solutions enumerated.
def cages(ev):
    c = next(iter(ev.values())); n = c['size']; m = cp_model.CpModel()
    x = [m.NewIntVar(1, n, '') for _ in range(n*n)]
    for i in range(n):
        m.AddAllDifferent(x[i*n:i*n+n]); m.AddAllDifferent(x[i::n])
    for k in c['cages']: m.Add(sum(x[i] for i in k['cells']) == k['sum'])
    for i, d in c['givens']: m.Add(x[i] == d)
    class Cb(cp_model.CpSolverSolutionCallback):
        def __init__(s): super().__init__(); s.o = []
        def on_solution_callback(s): s.o.append(''.join(str(s.Value(v)) for v in x))
    s = cp_model.CpSolver(); s.parameters.enumerate_all_solutions = True; cb = Cb(); s.Solve(m, cb)
    return cb.o


# Note 4: exact cover, placements limited to those covering the anchor.
def polyforms(ev):
    c = next(iter(ev.values())); W, H = c['width'], c['height']
    board = {(x, y) for x in range(W) for y in range(H)} - {tuple(h) for h in c['holes']}
    m = cp_model.CpModel(); cov = {b: [] for b in board}; opts = {}
    for pid, cells in c['pieces'].items():
        shapes = set(); s = [tuple(q) for q in cells]
        for f in range(2):
            for _ in range(4):
                s = [(-y, x) for x, y in s]; mx, my = min(x for x,_ in s), min(y for _,y in s)
                shapes.add(tuple(sorted((x-mx, y-my) for x, y in s)))
            s = [(-x, y) for x, y in s]
        opts[pid] = []
        for sh in shapes:
            for dx in range(W):
                for dy in range(H):
                    pl = {(x+dx, y+dy) for x, y in sh}
                    if pl <= board and tuple(c['anchors'][pid]) in pl:
                        v = m.NewBoolVar(''); opts[pid].append((v, pl))
                        for q in pl: cov[q].append(v)
        m.AddExactlyOne(v for v,_ in opts[pid])
    for q in board: m.AddExactlyOne(cov[q])
    out = []
    class Cb(cp_model.CpSolverSolutionCallback):
        def on_solution_callback(s):
            out.append('|'.join(pid+':'+','.join(f'{x}.{y}' for x, y in sorted(next(pl for v, pl in opts[pid] if s.Value(v)), key=lambda q: (q[1], q[0]))) for pid in sorted(opts)))
    s = cp_model.CpSolver(); s.parameters.enumerate_all_solutions = True; s.Solve(m, Cb())
    return out


# Note 5: vote on frame offsets, chain to F0, then intersect 4 random spheres.
def beacon(ev):
    rc, br = ev['relative-control.json'], ev['beacon-ranges.json']
    rots = [(p, s) for p in permutations(range(3)) for s in product((1,-1), repeat=3)]
    ap = lambda T, v: tuple(T[2]*T[1][i]*v[T[0][i]]+T[3][i] for i in range(3))
    pairs = {}
    for t in rc['ties']: pairs.setdefault((t['a'], t['b']), []).append(t)
    G = {'F0': ((0,1,2), (1,1,1), Fr(1), (0,0,0))}
    rel = {}
    for (a, b), ts in pairs.items():
        best = []
        for p, s in rots:
            for q in {Fr(x, y) for x in rc['scales'] for y in rc['scales']}:
                cnt = Counter(tuple(t['a_local'][i]-q*s[i]*t['b_local'][p[i]] for i in range(3)) for t in ts)
                o, k = cnt.most_common(1)[0]
                if k >= rc['genuine_per_pair']: best.append((p, s, q, o))
        assert len(best) == 1, (a, b, best); rel[a, b] = best[0]
    comp = lambda A, B: (tuple(B[0][A[0][i]] for i in range(3)), tuple(A[1][i]*B[1][A[0][i]] for i in range(3)), A[2]*B[2], ap(A, B[3]))
    def inv(T):
        p = [0]*3; s = [0]*3
        for i in range(3): p[T[0][i]] = i; s[T[0][i]] = T[1][i]
        N = (tuple(p), tuple(s), 1/Fr(T[2]), (0,0,0)); o = ap(N, T[3]); return N[:3]+(tuple(-v for v in o),)
    while len(G) < len(rc['frames']):
        for (a, b), T in rel.items():
            if a in G and b not in G: G[b] = comp(G[a], T)
            elif b in G and a not in G: G[a] = comp(G[b], inv(T))
    badt = [t['id'] for t in rc['ties'] if ap(G[t['a']], t['a_local']) != ap(G[t['b']], t['b_local'])]
    S = [(s['id'], ap(G[s['frame']], s['local']), s['squared_range']) for s in br['stations']]
    dist = lambda x, y: sum((u-v)**2 for u, v in zip(x, y))
    rng = random.Random(1); found = {}
    for _ in range(4000):
        q = rng.sample(S, 4); (_, p0, r0) = q[0]
        A = sympy.Matrix([[2*(p[i]-p0[i]) for i in range(3)] for _, p, _ in q[1:]])
        if A.det() == 0: continue
        bb = sympy.Matrix([r0-r+dist(p, (0,0,0))-dist(p0, (0,0,0)) for _, p, r in q[1:]])
        x = tuple(A.LUsolve(bb))
        if any(v.q != 1 for v in x): continue
        x = tuple(map(int, x)); found[x] = [i for i, p, r in S if dist(p, x) == r]
    top = sorted(found.items(), key=lambda kv: -len(kv[1]))[:3]
    out = []
    for x, v in top[:2]:
        rest = [i for i,_,_ in S if i not in v]; three = [i for i in rest if i not in top[0][1]+top[1][1]]
        for r in (three, rest): out.append(','.join(map(str, x))+'|'+','.join(sorted(badt))+'|'+','.join(sorted(r)))
    return out


# Note 6: meet in the middle on (mass, flux, class counts).
def shipment(ev):
    c = next(iter(ev.values())); it = c['items']; h = len(it)//2; K = len(c['class_counts'])
    def sums(part):
        L = [(0, 0, (0,)*K, 0)]
        for i, t in enumerate(part):
            L += [(m+t['mass'], f+t['flux'], tuple(v+(j==t['class']) for j, v in enumerate(k)), b|1<<i) for m, f, k, b in L]
        return L
    left = {}
    for m, f, k, b in sums(it[:h]): left.setdefault((m, f, k), []).append(b)
    out = []
    for m, f, k, b in sums(it[h:]):
        for a in left.get((c['total_mass']-m, c['total_flux']-f, tuple(x-y for x, y in zip(c['class_counts'], k))), ()):
            z = a | b << h; out.append(','.join(sorted(t['id'] for i, t in enumerate(it) if z>>i&1)))
    return out


# Note 7: fit the gates, then keep all non-dominated (toll, time, energy, risk).
def transit(ev):
    g, net = ev['gate-experiments.json'], ev['network.json']
    lo, hi = g['period_range']; sch = {}
    for x in g['gates']:
        f = [(p, a, s) for p in range(lo, hi+1) for a in range(p) for s in range(1, p)
             if sum(int((t-a) % p < s) != o for t, o in x['observations']) == x['faults']]
        assert len(f) == 1, (x['gate'], f); sch[x['gate']] = f[0]
    adj = {}
    for e in net['edges']: adj.setdefault(e[1], []).append(e)
    start, end = net['nodes'][0], net['nodes'][-1]; c1, c2 = net['checkpoints']
    colors = {e[7] for e in net['edges']}
    lab = {}; todo = [((start, None, frozenset(), start == c1, start == c2, ''), (0, 0, 0, 0), (start,))]
    fin = []
    while todo:
        nxt = []
        for (u, col, cs, v1, v2, vou), (toll, t, en, rk), path in todo:
            if u == end:
                if v1 and v2 and vou and cs == colors: fin.append((toll, t, path, vou))
                continue
            for i, _, w, c, d, e, r, k, gate in adj.get(u, ()):
                E, R = en+e, rk+r
                if E > net['energy'] or R > net['risk']: continue
                p, a, s = sch[gate]; dep = t
                while (dep-a) % p >= s: dep += 1
                T = dep+d
                if T > net['deadline']: continue
                fee = net['change_fee'] if col is not None and k != col else 0
                ch = [(vou, c)]
                if v1 and not vou and k == net['permit_color']: ch.append((i, max(0, c-net['permit_discount'])))
                for nv, cc in ch:
                    st = (w, k, cs | {k}, v1 or w == c1, v2 or w == c2, nv); key = st[:5]+(bool(nv),)
                    L = (toll+cc+fee, T, E, R); np = path+(w,); B = lab.setdefault(key, [])
                    if any(all(x <= y for x, y in zip(M, L)) and (M[0] < L[0] or (q, z) <= (np, nv)) for M, q, z in B): continue
                    B.append((L, np, nv)); nxt.append((st, L, np))
        todo = nxt
    fin.sort()
    toll, t, path, vou = fin[0]
    return [';'.join(f'{k}:{p},{a},{s}' for k, (p, a, s) in sorted(sch.items()))+'|'+'>'.join(path)+f'|{vou}|{toll}|{t}']


# Note 8: GF(2) elimination over the missing cells.
def parity(ev):
    c = next(iter(ev.values())); known = {int(k): v for k, v in c['known'].items()}; N = c['width']**2
    unk = [i for i in range(N) if i not in known]; piv = {}
    for p in c['parities']:
        b = p['parity']; row = 0
        for i in p['cells']:
            if i in known: b ^= known[i]
            else: row ^= 1 << unk.index(i)
        row |= b << len(unk)
        for k, r in piv.items():
            if row >> k & 1: row ^= r
        lowbits = row & ((1 << len(unk))-1)
        if not lowbits: assert not row; continue
        k = lowbits.bit_length()-1
        for j in piv:
            if piv[j] >> k & 1: piv[j] ^= row
        piv[k] = row
    free = [i for i in range(len(unk)) if i not in piv]; out = []
    for bits in product((0, 1), repeat=len(free)):
        v = dict(zip(free, bits))
        for k, r in piv.items(): v[k] = (r >> len(unk) & 1) ^ (sum(v[f] for f in free if r >> f & 1) & 1)
        s = ''.join(str(known[i] if i in known else v[unk.index(i)]) for i in range(N))
        if zlib.crc32(s.encode()) == c['checksum']: out.append(s)
    return out


# Note 9: majority vote for the permutation, L1 fit for each adjacency row.
def network(ev):
    c = next(iter(ev.values())); N = c['nodes']; n = len(N); perm = []
    for s in range(n):
        v = Counter(j for a, b in c['label_calibration'] for j in range(n) if a[j] == b[s]).most_common(2)
        perm.append(v[0][0]); assert v[0][1] >= len(c['label_calibration'])-2 > v[1][1], v
    assert sorted(perm) == list(range(n))
    P = np.array([t['probe'] for t in c['probe_tests']]); M = np.array([t['measured'] for t in c['probe_tests']]); q = len(P)
    A = np.zeros((n, n), int)
    for s in range(n):
        r = linprog(np.r_[np.zeros(n), np.ones(q)], A_ub=np.block([[P, -np.eye(q)], [-P, -np.eye(q)]]), b_ub=np.r_[M[:,s], -M[:,s]], bounds=[(0,1)]*n+[(0,None)]*q)
        x = np.rint(r.x[:n]).astype(int); assert (P@x != M[:,s]).sum() <= c['max_corrupt_per_channel']; A[perm[s]] = x
    assert (A == A.T).all() and not A.trace()
    return [','.join(f'{N[i]}>{N[j]}' for i in range(n) for j in range(i+1, n) if A[i,j])+'|'+','.join(map(str, perm))]


# Note 10: solve 37 ANF coefficients from random clean subsets of samples.
def boolperm(ev):
    c = next(iter(ev.values())); rng = random.Random(7)
    mon = [0]+[1<<i for i in range(8)]+[1<<i|1<<j for i in range(8) for j in range(i)]
    row = [sum(1 << k for k, m in enumerate(mon) if x & m == m) for x in range(256)]
    ex = c['examples']; tab = [0]*256
    for bit in range(8):
        best = (999,)
        for tries in range(3000):
            piv = {}
            for i in rng.sample(range(len(ex)), len(ex)):
                r = row[ex[i][0]] | (ex[i][1] >> bit & 1) << 37
                for k, q in piv.items():
                    if r >> k & 1: r ^= q
                lb = r & (1 << 37)-1
                if not lb: continue
                k = lb.bit_length()-1
                for j in piv:
                    if piv[j] >> k & 1: piv[j] ^= r
                piv[k] = r
                if len(piv) == 37: break
            co = sum((r >> 37 & 1) << k for k, r in piv.items())
            f = [bin(co & row[x]).count('1') & 1 for x in range(256)]
            best = min(best, (sum(f[x] != (y >> bit & 1) for x, y in ex), f))
            if best[0] <= len(ex)//10 and tries > 300: break
        for x in range(256): tab[x] |= best[1][x] << bit
    assert sorted(tab) == list(range(256))
    msg = bytes(tab.index(b) for b in c['ciphertext']); assert zlib.crc32(msg) == c['crc32']
    return [msg.decode()+'|'+bytes(tab).hex()]


# Note 11: all C(21,10) left sides that satisfy the quotas.
def cut(ev):
    c = next(iter(ev.values())); n = c['vertices']; best = (10**9,)
    Q = [(sum(1 << v for v in q['vertices']), q['left_count']) for q in c['quotas']]
    for L in combinations(range(1, n), c['left_size']-1):
        m = 1 | sum(1 << v for v in L)
        if all(bin(m & q).count('1') == k for q, k in Q):
            best = min(best, (sum(w for a, b, w in c['edges'] if (m >> a ^ m >> b) & 1), (0,)+L))
    return [f'{best[0]}|'+','.join(map(str, best[1]))]


# Note 12: true matches share one translation, so count the offsets.
def clouds(ev):
    c = next(iter(ev.values())); out = []
    for s in sorted(c['scans'], key=lambda s: s['id']):
        f = []
        for p in permutations(range(3)):
            for g in product((1,-1), repeat=3):
                t, k = Counter(tuple(q[i]-g[i]*l[p[i]] for i in range(3)) for q in c['global'] for l in s['points']).most_common(1)[0]
                if k == c['matching_points']: f.append(p+g+t)
        assert len(f) == 1, f; out.append(s['id']+':'+','.join(map(str, f[0])))
    return [';'.join(out)]


# Note 13: check all 9! matchings for blocking pairs.
def stable(ev):
    c = next(iter(ev.values())); L, R, W = c['left_preferences'], c['right_preferences'], c['costs']; n = len(L)
    l = [[p.index(j) for j in range(n)] for p in L]; r = [[p.index(i) for i in range(n)] for p in R]; best = None
    for m in permutations(range(n)):
        inv = [0]*n
        for i, j in enumerate(m): inv[j] = i
        if any(l[i][j] < l[i][m[i]] and r[j][i] < r[j][inv[j]] for i in range(n) for j in range(n)): continue
        k = (sum(W[i][m[i]] for i in range(n)), m); best = min(best or k, k)
    return [f'{best[0]}|'+','.join(map(str, best[1]))]


# Note 14: bitmask DP over (current node, visited set).
def itinerary(ev):
    c = next(iter(ev.values())); W = c['costs']; n = len(W); pre = [0]*n
    for a, b in c['precedence']: pre[b] |= 1 << a
    @lru_cache(None)
    def f(u, m):
        if m == (1 << n)-1: return (0, (u,)) if u == n-1 else (10**9, ())
        if u == n-1: return (10**9, ())
        b = (10**9, ())
        for v in range(n):
            if not m >> v & 1 and W[u][v] is not None and pre[v] & ~m == 0:
                k, p = f(v, m | 1 << v)
                if p: b = min(b, (k+W[u][v], (u,)+p))
        return b
    k, p = f(0, 1); return [f'{k}|'+','.join(map(str, p))]


# Note 15: branch and bound graph colouring.
def spectrum(ev):
    c = next(iter(ev.values())); W = c['costs']; n = len(W); nb = [[] for _ in range(n)]
    for a, b in c['edges']: nb[max(a, b)].append(min(a, b))
    lb = [0]*(n+1)
    for i in range(n-1, -1, -1): lb[i] = lb[i+1]+min(W[i])
    best = [10**9, None]; x = []
    def go(i, k):
        if k+lb[i] >= best[0]: return
        if i == n: best[:] = [k, ''.join(map(str, x))]; return
        for v in range(4):
            if all(x[j] != v for j in nb[i]): x.append(v); go(i+1, k+W[i][v]); x.pop()
    go(0, 0); return [f'{best[0]}|{best[1]}']


# Note 16: meet in the middle on (sum, cube sum, count).
def cubes(ev):
    c = next(iter(ev.values())); W = c['weights']; n = len(W); h = n//2
    def sums(r):
        L = [(0, 0, 0, 0)]
        for i in r: L += [(s+W[i], q+(i+1)**3, k+1, b | 1 << i) for s, q, k, b in L]
        return L
    left = {}
    for s, q, k, b in sums(range(h)): left.setdefault((s, q, k), []).append(b)
    out = []
    for s, q, k, b in sums(range(h, n)):
        for a in left.get((c['sum']-s, c['check']-q, 15-k), ()):
            v = ','.join(str(i) for i in range(n) if (a|b) >> i & 1)
            if hashlib.sha256(v.encode()).hexdigest() == c['answer_sha256']: out.append(v)
    return out


# Note 17: fit the datums, then count satisfied ranges at every grid point.
def beacon2d(ev):
    cp, sv = ev['control-points.json'], ev['surveys.json']; T = {}; bad = []
    for fr in sorted({t['frame'] for t in cp['ties']}):
        ts = [t for t in cp['ties'] if t['frame'] == fr]; f = []
        for p in ((0,1),(1,0)):
            for g in product((1,-1), repeat=2):
                for k in cp['scales']:
                    loc = lambda l: tuple(k*g[i]*l[p[i]] for i in range(2))
                    o, n = Counter(tuple(t['global'][i]-loc(t['local'])[i] for i in range(2)) for t in ts).most_common(1)[0]
                    if n == cp['valid_per_frame']: f.append((p, g, k, o))
        assert len(f) == 1, f; T[fr] = p, g, k, o = f[0]
        bad += [t['id'] for t in ts if tuple(k*g[i]*t['local'][p[i]]+o[i] for i in range(2)) != tuple(t['global'])]
    S = []
    for s in sv['stations']:
        p, g, k, o = T[s['frame']]; S.append((s['id'], *(k*g[i]*s['local'][p[i]]+o[i] for i in range(2)), s['square_range']))
    L = sv['limit']; a = np.arange(-L, L+1, dtype=np.int64); cnt = np.zeros((len(a),)*2, np.int8)
    for _, x, y, r in S: cnt += ((a-x)**2)[:,None]+((a-y)**2)[None,:] == r
    out = []
    for i, j in np.argwhere(cnt == sv['valid_ranges']):
        x0, y0 = int(a[i]), int(a[j])
        out.append(f'{x0},{y0}|'+','.join(sorted(bad))+'|'+','.join(sorted(s for s, x, y, r in S if (x-x0)**2+(y-y0)**2 != r)))
    return out


# Note 18: majority height per pair, then merge clusters from the bottom up.
def tree(ev):
    c = next(iter(ev.values())); D = {}
    for a, b, h in c['replicates']: D.setdefault((min(a,b), max(a,b)), Counter())[h] += 1
    d = {k: v.most_common(1)[0][0] for k, v in D.items()}
    cl = [frozenset([x]) for x in c['leaves']]; out = []
    for h in sorted(set(d.values())):
        e = [k for k in d if d[k] == h]; U = [x for x in cl if any(a in x or b in x for a, b in e)]
        assert len(U) == 2 and len(e) == len(U[0])*len(U[1]), (h, U)
        cl = [x for x in cl if x not in U]+[U[0] | U[1]]; out.append(f'{h}:'+','.join(sorted(U[0] | U[1])))
    assert len(cl) == 1; return [';'.join(out)]


# Note 19: integer min-cost flow.
def flow(ev):
    c = next(iter(ev.values())); n = c['nodes']; m = cp_model.CpModel()
    x = {e[0]: m.NewIntVar(0, e[3], '') for e in c['edges']}
    for v in range(n):
        m.Add(sum(x[e[0]] for e in c['edges'] if e[1] == v)-sum(x[e[0]] for e in c['edges'] if e[2] == v) == c['demand']*((v == 0)-(v == n-1)))
    m.Minimize(sum(x[e[0]]*e[4] for e in c['edges']))
    s = cp_model.CpSolver(); assert s.Solve(m) == cp_model.OPTIMAL
    return [f'{int(s.ObjectiveValue())}|'+','.join(f'{k}:{s.Value(v)}' for k, v in sorted(x.items()) if s.Value(v))]


# Note 20: positions from random spanning trees, keep the best supported one.
def street(ev):
    c = next(iter(ev.values())); E = c['constraints']; rng = random.Random(3)
    labels = sorted({v for e in E for v in e[:2]}); best = (-1,)
    for _ in range(5000):
        pos = {labels[0]: 0}; es = E[:]; rng.shuffle(es)
        while len(pos) < len(labels):
            for a, b, d in es:
                if a in pos and b not in pos: pos[b] = pos[a]+d
                elif b in pos and a not in pos: pos[a] = pos[b]-d
        best = max(best, (sum(pos[b]-pos[a] == d for a, b, d in E), sorted(labels, key=pos.get)), key=lambda t: t[0])
    return [v for v in (','.join(best[1]), ','.join(best[1][::-1])) if hashlib.sha256(v.encode()).hexdigest() == c['answer_sha256']]

SOLVERS = [plates, nonogram, cages, polyforms, beacon, shipment, transit, parity, network, boolperm,
           cut, clouds, stable, itinerary, spectrum, cubes, beacon2d, tree, flow, street]


# Solve each note, use its answer as the next key, check every SHA-256.
def main(path):
    census, nb, pages, bodies = load(path); salt = bytes.fromhex(nb['salt'])
    parts = [f(census[i]) for i, f in enumerate((bunkroom, procession, witness))]
    assert all(len(p) == 1 for p in parts)
    cands = [hashlib.sha256(json.dumps([p[0] for p in parts], separators=(',', ':')).encode()).hexdigest()]
    print('token', cands[0])
    for n in sorted(pages):
        for k in cands:
            try: pt = decrypt(k, salt, n, base64.b64decode(bodies[n]))
            except zlib.error: continue
            if hashlib.sha256(pt).hexdigest() == pages[n]['sha256']: break
        else: sys.exit(f'note {n}: no candidate decrypts')
        print(f'note {n} verified', flush=True)
        if n == max(pages): print(pt.decode()); return
        cands = SOLVERS[n-1]({e['name']: e['json'] for e in json.loads(pt)['evidence']})

if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: python3 "Seraphite Headcount.py" Seraphite_Headcount.csv')
    main(sys.argv[1])
