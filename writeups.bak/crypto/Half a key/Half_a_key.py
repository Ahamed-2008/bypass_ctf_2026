import json
import sys

from Crypto.Cipher import AES
from fpylll import IntegerMatrix, LLL
from sympy import Poly, ZZ, symbols

d = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "leak.json"))
N, e, p_hi, k = d["N"], d["e"], d["p_high_bits_known"], d["unknown_bits"]
ct = bytes.fromhex(d["flag_ciphertext"])
X = 1 << k
x = symbols("x")
f = Poly(x + p_hi, x, domain=ZZ)


def coppersmith(m, t):
    polys = [Poly(N ** (m - i), x, domain=ZZ) * f ** i for i in range(m)]
    polys += [Poly(x ** j, x, domain=ZZ) * f ** m for j in range(t)]
    n = len(polys)
    B = IntegerMatrix(n, n)
    for r, g in enumerate(polys):
        for (deg,), c in g.compose(Poly(X * x, x, domain=ZZ)).terms():
            B[r, deg] = int(c)
    LLL.reduction(B)
    for r in range(n):
        coeffs = [B[r, j] // X ** j for j in range(n)]
        if not any(coeffs):
            continue
        for root in Poly(coeffs[::-1], x, domain=ZZ).ground_roots():
            cand = p_hi + int(root)
            if 0 <= int(root) < X and N % cand == 0:
                return cand
    return None


p = next(filter(None, (coppersmith(m, m) for m in range(2, 9))))
q = N // p
assert p * q == N
print("p =", p)
print("q =", q)

key = p.to_bytes(64, "big")[:16]
flag = AES.new(key, AES.MODE_CTR, nonce=b"").decrypt(ct)
print(flag.decode())
