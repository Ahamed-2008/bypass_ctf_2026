"""Stage 2: rebuild the keystream from the leaked key and open the blob.

Usage: python3 solve.py capture.pcap dump.bin
"""
import hashlib
import re
import sys

from pcap_core import dns_queries


def keystream(key, length):
    """block_i = SHA-256(key || "CTR" || uint32be(i))"""
    out = bytearray()
    counter = 0
    while len(out) < length:
        out += hashlib.sha256(key + b"CTR" + counter.to_bytes(4, "big")).digest()
        counter += 1
    return bytes(out[:length])


def main():
    pcap = sys.argv[1] if len(sys.argv) > 1 else "capture.pcap"
    dump = sys.argv[2] if len(sys.argv) > 2 else "dump.bin"

    key = bytes(q.txid & 0xFF for q in dns_queries(pcap))
    if len(key) != 16:
        sys.exit(f"expected 16 key bytes, got {len(key)}")
    with open(dump, "rb") as f:
        blob = f.read()

    plain = bytes(a ^ b for a, b in zip(blob, keystream(key, len(blob))))
    match = re.search(rb"BYPASS_CTF\{[\x20-\x7e]*?\}", plain)
    if not match:
        sys.exit("flag not found: wrong key or wrong keystream")

    print("key   :", key.hex())
    print("offset:", match.start(), "of", len(blob))
    print("flag  :", match.group().decode())


if __name__ == "__main__":
    main()
