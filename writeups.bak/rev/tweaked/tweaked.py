#!/usr/bin/env python3
# Solver for the "tweaked" licensing-server reversing challenge.
# Recovers the 50-byte key accepted by verify-at-runtime logic.
# Deps: Python 3 stdlib + system `objdump` (binutils). No pip packages.
# Usage: python3 tweaked.py [path-to-binary]   (default: ./tweaked)

import subprocess, re, sys

BIN = sys.argv[1] if len(sys.argv) > 1 else "./tweaked"
KEY = 0x3c  # boot() XOR key; 0xc3 only if ptrace sees a debugger (trap)

def rodata(path):
    out = subprocess.check_output(
        ["objdump", "-s", "-j", ".rodata", path]).decode()
    mem = {}
    for line in out.splitlines():
        m = re.match(r'\s*([0-9a-f]{4,})\s+((?:[0-9a-f]{2,8}\s){1,4})', line)
        if not m:
            continue
        addr = int(m.group(1), 16)
        hexs = m.group(2).replace(' ', '')
        for i in range(0, len(hexs), 2):
            mem[addr + i // 2] = int(hexs[i:i+2], 16)
    return mem

def grab(mem, vaddr, n):
    return bytes(mem[vaddr + i] for i in range(n))

def ror8(v, c):
    c &= 7
    return ((v >> c) | (v << (8 - c))) & 0xff

def main():
    mem = rodata(BIN)
    dec = lambda b: bytes(x ^ KEY for x in b)
    SBOX = dec(grab(mem, 0x21e0, 256))  # eSBOX -> SBOX
    TGT  = dec(grab(mem, 0x20e0, 50))   # eTGT  -> TGT
    K1   = dec(grab(mem, 0x21a0, 50))   # eK1   -> K1
    K2   = dec(grab(mem, 0x2160, 50))   # eK2   -> K2
    R    = dec(grab(mem, 0x2120, 50))   # eR    -> R (rotations)

    assert len(set(SBOX)) == 256, "SBOX is not a bijection"
    INV = [0] * 256
    for i, v in enumerate(SBOX):
        INV[v] = i

    # check[i]: rol((K1[i] + SBOX[in[i]]) & 0xff, R[i]) ^ K2[i] == TGT[i]
    flag = bytearray()
    for i in range(50):
        s = ror8(TGT[i] ^ K2[i], R[i])   # undo xor K2, undo rol
        s = (s - K1[i]) & 0xff           # undo add K1
        flag.append(INV[s])              # undo SBOX substitution

    # forward re-check against TGT
    for i in range(50):
        al = (K1[i] + SBOX[flag[i]]) & 0xff
        al = ((al << (R[i] & 7)) | (al >> (8 - (R[i] & 7)))) & 0xff
        al ^= K2[i]
        assert al == TGT[i], f"mismatch at {i}"

    print(flag.decode())

if __name__ == "__main__":
    main()
