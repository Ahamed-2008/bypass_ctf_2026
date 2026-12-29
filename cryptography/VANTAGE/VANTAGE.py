import importlib.util
import os
import re
import sys

KNOWN = b"vantage-markets:"


def load_cipher(path):
    spec = importlib.util.spec_from_file_location("vantage_cipher", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def recover(cipher, nonce, ct):
    zero_key = bytes(16)
    ks0 = xor(ct, KNOWN)
    ref = cipher.keystream_block(zero_key, nonce, 0)
    pt = b""
    for i in range(0, len(ct), 16):
        delta = xor(ref, cipher.keystream_block(zero_key, nonce, i // 16))
        pt += xor(ct[i:i + 16], xor(ks0, delta))
    return pt


def main():
    cipher_path = sys.argv[1] if len(sys.argv) > 1 else "cipher.py"
    output_path = sys.argv[2] if len(sys.argv) > 2 else "output.txt"
    cipher = load_cipher(cipher_path)

    S = cipher.SBOX
    assert all(S[a ^ b] == S[a] ^ S[b] for a in range(256) for b in range(256))
    print("[+] S-box is linear over GF(2)")

    key, nonce = os.urandom(16), os.urandom(12)
    msg = KNOWN + os.urandom(60)
    assert recover(cipher, nonce, cipher.encrypt(key, nonce, msg)) == msg
    print("[+] self-test on a random key passed")

    text = open(output_path).read()
    nonce = bytes.fromhex(re.search(r"nonce\s*=\s*([0-9a-f]+)", text)[1])
    ct = bytes.fromhex(re.search(r"cipher\s*=\s*([0-9a-f]+)", text)[1])
    pt = recover(cipher, nonce, ct)
    print("[+] plaintext:", pt.decode())
    print("[+] flag:", re.search(r"BYPASS_CTF\{.*?\}", pt.decode())[0])


if __name__ == "__main__":
    main()
