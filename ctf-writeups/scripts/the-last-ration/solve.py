import json, sys, hashlib, hmac
from fpylll import IntegerMatrix, LLL, BKZ
from fpylll.algorithms.bkz2 import BKZReduction
d = json.load(open(sys.argv[1])); M = json.load(open(sys.argv[2]))
D = d['dispatchers']; core = M['core0']
maps = [{x: x for x in core}, {x: M['m01'][str(x)] for x in core}, {x: M['m02'][str(x)] for x in core}]
NC = len(core); NL = 8
nv = 2*NC + 3*NL  # w0_j, w1_j, locals
S = [2**12]*(2*NC) + [2**4]*(3*NL)
eqs = []  # (coef vector over centered vars, const, q, cut)
for i, disp in enumerate(D):
    q = disp['field']; tk = disp['tickets']
    pos = {}
    for j, x in enumerate(core): pos[maps[i][x]] = j
    locs = [t for t in tk if t not in pos]
    assert len(locs) == NL
    lpos = {t: m for m, t in enumerate(locs)}
    for cut, salt, coefs, R in disp['receipts']:
        c = [0]*nv; const = salt - (R << cut) - 2**(cut-1)
        for a, t in zip(coefs, tk):
            if t in pos:
                j = pos[t]
                f0, f1, k0 = [(1,256,0),(256,1,0),(1,-256,65280)][i]
                c[2*j] += a*f0; c[2*j+1] += a*f1
                const += a*(k0 + 128*f0 + 128*f1)
            else:
                m = 2*NC + i*NL + lpos[t]
                c[m] += a; const += a*32768
        eqs.append(([v % q for v in c], const % q, q, cut))
ne = len(eqs); n = nv + ne + 1
B = IntegerMatrix(n, n)
for v in range(nv):
    B[v, v] = S[v]
    for k, (c, _, q, cut) in enumerate(eqs): B[v, nv+k] = c[v] * 2**(20-cut)
for k, (c, const, q, cut) in enumerate(eqs):
    B[nv+k, nv+k] = q * 2**(20-cut)
    B[n-1, nv+k] = const * 2**(20-cut)
B[n-1, n-1] = 2**19
LLL.reduction(B)
def check(B):
    for r in range(n):
        row = list(B[r])
        if abs(row[-1]) == 2**19:
            s = 1 if row[-1] > 0 else -1
            vals = [s*row[v]//S[v] for v in range(nv)]
            w = [vals[v] + 128 for v in range(2*NC)]
            if all(0 <= x < 256 for x in w): return w
    return None
w = check(B)
if w is None:
    print("LLL failed, BKZ"); BKZReduction(B)(BKZ.Param(20, strategies=BKZ.DEFAULT_STRATEGY, max_loops=4)); w = check(B)
assert w
order = sorted(core, key=lambda x: x)  # aliases in dispatcher 0 are the ticket values themselves
idx = {x: j for j, x in enumerate(core)}
key = hashlib.sha256(b"SALT-LAKE/QUARANTINE\x00" + b"".join(bytes([w[2*idx[x]], w[2*idx[x]+1]]) for x in order)).digest()
t = d['transmission']; nonce = bytes.fromhex(t['nonce']); enc = bytes.fromhex(t['dispatch'])
print("seal ok:", hmac.compare_digest(hmac.digest(key, b"receipt\x00"+enc+nonce, "sha256"), bytes.fromhex(t['seal'])))
st = hashlib.shake_256(b"dispatch\x00"+key+nonce).digest(len(enc))
print(bytes(a^b for a, b in zip(enc, st)))