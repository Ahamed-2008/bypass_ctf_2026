import hashlib
import json
import sys
from math import isqrt

from Crypto.Cipher import AES
from gmpy2 import invert, mpz, powmod
from sympy import factorint
from sympy.ntheory.modular import crt


def bsgs(g, y, q, p):
    m = isqrt(q) + 1
    table, e = {}, mpz(1)
    for j in range(m):
        table.setdefault(e, j)
        e = e * g % p
    step = invert(powmod(g, m, p), p)
    for i in range(m):
        if y in table:
            return i * m + table[y]
        y = y * step % p
    raise ValueError("no discrete log in subgroup")


def main(path):
    with open(path) as f:
        d = json.load(f)
    p, g, A = mpz(d["p"]), mpz(d["g"]), mpz(d["A"])
    n = p - 1
    factors = factorint(int(n), limit=10**7)
    assert all(e == 1 for e in factors.values())
    assert all(powmod(g, n // q, p) != 1 for q in factors)

    residues = [
        int(bsgs(powmod(g, n // q, p), powmod(A, n // q, p), q, p))
        for q in factors
    ]
    a = int(crt(list(factors), residues)[0])
    assert powmod(g, a, p) == A

    key = hashlib.sha256(a.to_bytes((a.bit_length() + 7) // 8, "big")).digest()[:16]
    cipher = AES.new(key, AES.MODE_CTR, nonce=b"", initial_value=0)
    print(cipher.decrypt(bytes.fromhex(d["flag_ciphertext"])).decode())


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "beacon.json")
