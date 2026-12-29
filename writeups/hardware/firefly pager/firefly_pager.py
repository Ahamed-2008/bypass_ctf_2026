#!/usr/bin/env python3
"""firefly pager - BYPASS CTF solver (refer GitHub)

Usage:
    python3 firefly_pager.py firefly_pager.bin            # static, no dependencies
    python3 firefly_pager.py firefly_pager.bin --emulate  # needs: pip install unicorn
"""
import struct
import sys

MASK = 0xFFFFFFFF
SEED = 0xDEC0AD42      # built byte by byte on the stack at 0xFC-0x10C
CONSTS = 0xEC          # three 32-bit constants used by the real routine
DECOY_CT = (0x164, 28)
REAL_CT = (0x180, 33)


def rotl(x, n):
    return ((x << n) | (x >> (32 - n))) & MASK


def quarter_round(s):
    """ChaCha quarter-round, firmware function at 0x18."""
    a, b, c, d = s
    a = (a + b) & MASK
    d = rotl(d ^ a, 16)
    c = (c + d) & MASK
    b = rotl(b ^ c, 12)
    a = (a + b) & MASK
    d = rotl(d ^ a, 8)
    c = (c + d) & MASK
    b = rotl(b ^ c, 7)
    return [a, b, c, d]


def keystream(fw, length):
    """Real generator, firmware function at 0x98."""
    k0, k1, k2 = struct.unpack_from("<3I", fw, CONSTS)
    state = [SEED, k0, SEED ^ k1, k2]
    for _ in range(4):
        state = quarter_round(state)
    out = bytearray()
    for i in range(length):
        # byte i = state word (i % 4), byte lane (i // 4) % 4
        out.append((state[i % 4] >> (8 * ((i // 4) % 4))) & 0xFF)
        if i % 4 == 3:
            state = quarter_round(state)
    return bytes(out)


def static(fw):
    off, n = DECOY_CT
    key = (SEED ^ 0x5A5A5A5A) & 0xFF
    print("[-] decoy (never sent):", bytes(b ^ key for b in fw[off:off + n]).decode())

    off, n = REAL_CT
    flag = bytes(c ^ k for c, k in zip(fw[off:off + n], keystream(fw, n)))
    print("[+] flag:", flag.decode())


def emulate(fw):
    from unicorn import (Uc, UC_ARCH_ARM, UC_HOOK_MEM_WRITE,
                         UC_MODE_MCLASS, UC_MODE_THUMB)
    from unicorn.arm_const import UC_ARM_REG_SP

    sp, reset = struct.unpack_from("<2I", fw, 0)
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    mu.mem_map(0x00000000, 0x1000)      # flash
    mu.mem_map(0x20000000, 0x8000)      # RAM
    mu.mem_map(0x40000000, 0x1000)      # output register
    mu.mem_write(0, fw)
    mu.reg_write(UC_ARM_REG_SP, sp)

    sent = bytearray()

    def on_write(_mu, _access, _addr, _size, value, _data):
        sent.append(value & 0xFF)

    mu.hook_add(UC_HOOK_MEM_WRITE, on_write, begin=0x40000000, end=0x40000000)
    mu.emu_start(reset, 0x15C, count=200000)    # 0x15C = final wfi
    print("[+] sent to 0x40000000:", sent.decode())


def main():
    args = [a for a in sys.argv[1:] if a != "--emulate"]
    if len(args) != 1:
        sys.exit(__doc__)
    with open(args[0], "rb") as f:
        fw = f.read()
    emulate(fw) if "--emulate" in sys.argv else static(fw)


if __name__ == "__main__":
    main()
