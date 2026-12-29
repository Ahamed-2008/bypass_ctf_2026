---
title: "DNS TXID Breadcrumb"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: forensics
difficulty: TBD
points: 200
flag_format: "BYPASS_CTF{...}"
author: "TBD"
---

# DNS TXID Breadcrumb

## 1. Problem

**DNS TXID Breadcrumb** (two files: `capture.pcap`, `dump.bin`)

> *An endpoint was beaconing out while an encrypted blob sat on disk. We captured the traffic and grabbed the blob. Work out what actually left the network — that traffic carries a 16-byte key — then open the blob with it.*
>
> *dump.bin is a raw keystream XOR (no header). The keystream is SHA-256 in counter mode: for each 32-byte block i = 0,1,2,…, block_i = SHA-256(key + b"CTR" + i.to_bytes(4, "big")), concatenated.*

## 2. Logic — how to find the weakness

The challenge has two halves: a `capture.pcap` of 16 DNS queries, and a 512-byte `dump.bin` with no header. Neither file is enough alone: the capture holds the key, the blob holds the flag. The prompt maps onto the structure exactly:

- *"Work out what actually left the network."* — the obvious channel is a **decoy**. All 16 queries ask for the same name, and its first label is hex for `not_the_real_channel`. A name that never changes cannot be carrying a 16-byte key.
- *"That traffic carries a 16-byte key."* — 16 packets, 16 bytes: **one key byte per packet**. The puzzle is finding which field holds it.
- *"A raw keystream XOR (no header)."* — `dump.bin` has no signature to identify, so the blob gives no clue about itself. The key has to come from the other file.

Comparing the packets field by field leaves one candidate:

| Field | Behaviour across the 16 packets | Verdict |
|---|---|---|
| Query name | Identical every time | Decoy |
| Timing | Exactly 1.001 s apart | Constant |
| Source port | 40000 to 40015, +1 each | Counter |
| IP ID | `0x1000` to `0x100f`, +1 each | Counter |
| UDP checksum | Always `0x0000` | Unused |
| **DNS transaction ID** | **Irregular** | **The channel** |

The transaction ID is two bytes, and splitting it settles the matter:

```text
high bytes = 55 53 45 5f 54 48 45 5f 4c 4f 57 5f 49 44 53 21  ->  "USE_THE_LOW_IDS!"
low bytes  = 32 85 e6 42 a1 af fb bb 46 ff a9 74 9c eb e3 4a  ->  the key
```

The weakness is twofold. First, the key was **sent in the clear**: a transaction ID is normally a random number nobody reads, which makes it a good hiding place but not a protected one. Second, a keystream XOR has no secret beyond its key, so anyone holding the capture can rebuild the keystream and open the blob.

## 3. Attack method

**Stage 1 — the capture.** Read the DNS transaction ID of each query in packet order, and split it into two bytes:

| Item | Method | Answer |
|---|---|---|
| Decoy name | Hex-decode the first label | `not_the_real_channel` |
| Hint | High byte of each transaction ID | `USE_THE_LOW_IDS!` |
| Key | Low byte of each transaction ID | 16 bytes |

```text
key = 3285e642a1affbbb46ffa9749cebe34a
```

**Stage 2 — the blob.** Feed the key into the published keystream rule and XOR:

```text
block_i    = SHA256( key || "CTR" || uint32be(i) ), i = 0,1,2,...,15
plaintext  = dump.bin XOR ( block_0 || block_1 || ... || block_15 )
```

The 512-byte blob needs exactly 16 blocks. The plaintext is not a clean text file: the flag sits at **offset 288**, with random-looking filler on both sides. A check that expects the whole output to be readable will reject the right key, so search for `BYPASS_CTF{` instead.

**Where it can go wrong.** The label and counter format matter as much as the key. I recovered the correct key before I had the keystream rule, and standard ciphers (AES modes, RC4, ChaCha20 and others) and plain SHA-256 counter variants all failed. The missing piece was the `"CTR"` label between the key and the counter.

The result self-verifies: a wrong key or rule gives random bytes, while the right one gives a complete, readable flag in the expected format.

## 4. Script

The whole solve fits in one short script (`python3 solve.py capture.pcap dump.bin`):

```python
import hashlib, re, struct, sys

cap, blob = (open(p, "rb").read() for p in sys.argv[1:3])
txids, pos = [], 24                                  # skip the pcap file header
while pos < len(cap):
    size = struct.unpack("<I", cap[pos + 8:pos + 12])[0]
    frame = cap[pos + 16:pos + 16 + size]
    txids.append(frame[42:44])                       # 14 Ethernet + 20 IPv4 + 8 UDP
    pos += 16 + size
print("high bytes:", bytes(t[0] for t in txids).decode())
key = bytes(t[1] for t in txids)
print("key       :", key.hex())
stream = b"".join(hashlib.sha256(key + b"CTR" + i.to_bytes(4, "big")).digest() for i in range(16))
plain = bytes(a ^ b for a, b in zip(blob, stream))
print("flag      :", re.search(rb"BYPASS_CTF\{.*?\}", plain).group().decode())
```

```text
high bytes: USE_THE_LOW_IDS!
key       : 3285e642a1affbbb46ffa9749cebe34a
flag      : BYPASS_CTF{dns_txid_br34dcrumb_n0_s1gn4tur3_cr0ss_4rt1f4ct}
```

The repo version also prints the field-by-field comparison. It is Python 3 standard library only and reproduces the flag from the two raw files in under a second:

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/crossstalk-scripts

```bash
PCAP=capture.pcap DUMP=dump.bin ./run_all.sh
```

## 5. Flag

```text
BYPASS_CTF{dns_txid_br34dcrumb_n0_s1gn4tur3_cr0ss_4rt1f4ct}
```
