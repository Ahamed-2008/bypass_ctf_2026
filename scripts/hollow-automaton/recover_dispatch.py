"""Stage 0: break the VM and run its program backwards to recover the dispatch.

1. ASMB  -> physical-to-logical instruction decoder (affine over GF(2), outliers rejected)
2. TRCE  -> export permutation + XOR mask (majority vote)
3. TRCE  -> opcode numbering (all 7! orders)
4. PROG + TERM -> initial frame, checked by CRC32
"""
import itertools, random, sys, zlib
from collections import Counter
from cvm_core import sections

NAMES = "XOR ADD ROL SWAP MIX MUL XORMIX".split()
S = sections()
be = lambda b: int.from_bytes(b, "big")
rol = lambda v, n: ((v << (n % 8)) | (v >> (8 - n % 8))) & 255

# --- 1. instruction encoding -------------------------------------------------
a = S[b"ASMB"]
pairs = [(be(a[i:i+3]), be(a[i+3:i+6])) for i in range(0, len(a), 6)]   # logical, physical

def fit(ps):
    basis = {}
    for l, p in ps:
        x, y = (p << 1) | 1, l
        while x:
            b = x.bit_length()
            if b not in basis:
                basis[b] = (x, y)
                break
            x ^= basis[b][0]; y ^= basis[b][1]
    return basis

def decode(basis, p):
    x, y = (p << 1) | 1, 0
    while x:
        b = x.bit_length()
        if b not in basis:
            return None
        x ^= basis[b][0]; y ^= basis[b][1]
    return y

best = (0, None)
for seed in range(300):
    q = pairs[:]; random.Random(seed).shuffle(q)
    b = fit(q[:26])
    best = max(best, (sum(decode(b, p) == l for l, p in pairs), seed))
q = pairs[:]; random.Random(best[1]).shuffle(q)
b = fit(q[:26])
basis = fit([(l, p) for l, p in pairs if decode(b, p) == l])
print(f"[1] encoder fits {best[0]}/{len(pairs)} assembler samples")

def stream(raw):
    out = []
    for i in range(0, len(raw), 3):
        x = decode(basis, be(raw[i:i+3]))
        assert x is not None
        out.append((x >> 16, x >> 8 & 255, x & 255))
    return out

# --- traces ------------------------------------------------------------------
t, o, traces = S[b"TRCE"], 0, []
while o < len(t):
    c = t[o]
    traces.append((t[o+1:o+81], stream(t[o+81:o+81+3*c]), t[o+81+3*c:o+161+3*c]))
    o += 161 + 3*c

# --- 2. export bus: exported[j] = cell[perm[j]] ^ mask[j] ----------------------
perm, mask = [], []
for j in range(80):
    votes = []
    for i in range(80):
        k, v = Counter(bf[i] ^ ex[j] for bf, _, ex in traces).most_common(1)[0]
        votes.append((v, i, k))
    _, i, k = max(votes)
    perm.append(i); mask.append(k)
assert sorted(perm) == list(range(80))
print("[2] export permutation and mask recovered")

# --- 3. opcode numbering -------------------------------------------------------
def step(s, op, a, b):
    if   op == 0: s[a] ^= b
    elif op == 1: s[a] = s[a] + b & 255
    elif op == 2: s[a] = rol(s[a], b)
    elif op == 3: s[a], s[b] = s[b], s[a]
    elif op == 4: s[a] = s[a] + s[b] & 255
    elif op == 5: s[a] = s[a] * (2*b + 1) & 255
    else:         s[a] ^= s[b]

def undo(s, op, a, b):
    if   op == 1: s[a] = s[a] - b & 255
    elif op == 2: s[a] = rol(s[a], -b % 8)
    elif op == 4: s[a] = s[a] - s[b] & 255
    elif op == 5: s[a] = s[a] * pow(2*b + 1, -1, 256) & 255
    else:         step(s, op, a, b)          # XOR, SWAP, XORMIX undo themselves

scores = []
for m in itertools.permutations(range(7)):
    ok = 0
    for bf, ins, ex in traces:
        s = list(bf)
        for op, x, y in ins:
            step(s, m[op], x, y)
        ok += all(s[perm[j]] ^ mask[j] == ex[j] for j in range(80))
    scores.append((ok, m))
scores.sort(reverse=True)
ok, m = scores[0]
print(f"[3] opcode order matches {ok}/{len(traces)} traces (runner-up {scores[1][0]}):",
      ", ".join(f"{i}={NAMES[v]}" for i, v in enumerate(m)))

# --- 4. run PROG backwards from TERM --------------------------------------------
prog, s = stream(S[b"PROG"]), [0] * 80
for j, v in enumerate(S[b"TERM"]):
    s[perm[j]] = v ^ mask[j]
for op, x, y in reversed(prog):
    undo(s, m[op], x, y)
f = bytes(s); n = f[2]; msg = f[3:3+n]
assert f[:2] == b"CV" and zlib.crc32(msg) == be(f[3+n:7+n])
print(f"[4] reversed {len(prog)} instructions, CRC32 valid")
print(msg.decode())
if len(sys.argv) > 1:
    open(sys.argv[1], "w").write(msg.decode())
