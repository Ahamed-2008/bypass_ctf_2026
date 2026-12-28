#!/usr/bin/env python3
import os
from Crypto.Cipher import AES
from forge import gf_mul, gf_inv, gf_sqrt, ghash, b2i, i2b, blocks

KEY = bytes.fromhex("00112233445566778899aabbccddeeff")
NONCE = bytes.fromhex("0123456789abcdef01234567")  # 12-byte nonce (standard J0)

def gcm(aad, pt):
    c = AES.new(KEY, AES.MODE_GCM, nonce=NONCE)
    c.update(aad)
    ct, tag = c.encrypt_and_digest(pt)
    return ct, tag

# two captured messages: empty AAD, single 16-byte ct block
ct1, tag1 = gcm(b"", os.urandom(16))
ct2, tag2 = gcm(b"", os.urandom(16))

# target: non-empty AAD + multi-block ct (like the challenge)
t_aad = b"checkpoint-clear-signal"
t_pt  = b"Fireflies held the gate tonight no contact for 3"
real_ct, real_tag = gcm(t_aad, t_pt)

# ---- run the attack with ONLY ct1/tag1/ct2/tag2 + target aad/ct ----
L = b2i((0).to_bytes(8,'big') + (128).to_bytes(8,'big'))
C1, C2 = b2i(ct1), b2i(ct2)
T1, T2 = b2i(tag1), b2i(tag2)
H2 = gf_mul(T1 ^ T2, gf_inv(C1 ^ C2))
H  = gf_sqrt(H2)
S  = T1 ^ gf_mul(C1, H2) ^ gf_mul(L, H)

forged = ghash(H, t_aad, real_ct) ^ S
print("real  tag:", real_tag.hex())
print("forged   :", i2b(forged).hex())
print("MATCH:", i2b(forged) == real_tag)

# also verify recovered H matches true H = E_K(0^128)
trueH = AES.new(KEY, AES.MODE_ECB).encrypt(b"\x00"*16)
print("H match  :", i2b(H) == trueH)
