---
title: "The Last Ration"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-27
category: crypto
difficulty: hard
points: 200
flag_format: "BYPASS{...}"
author: "epitaxy"
---

# The Last Ration

## 1. Problem

**The Last Ration** (one ZIP: `the_last_ration.zip`)

> *Salt Lake's quarantine zone has fallen silent. Three dispatchers left behind conflicting ration records, and the final shipment never arrived. Hidden among their discrepancies lies the last surviving transmission.*

The ZIP holds two files: `salt_lake.py`, the program that generated the challenge, and
`quarantine_receipts.json`, its output.

## 2. Logic — how to find the weakness

The source code shows exactly what was done. There are 64 secret **ration values** of two random bytes
each, shared by all three dispatchers, plus 8 private values per dispatcher. The flag is encrypted with
a key made from the 64 shared values, so those are the target. The prompt describes the rest:

- *"Three dispatchers left behind conflicting ration records"* — each dispatcher reads the same two
  bytes as a different number, and uses its own random ticket numbers for them.
- *"Hidden among their discrepancies"* — no dispatcher gives away enough alone. The differences between
  them are what make the values recoverable.

| Dispatcher | Prime | Value of bytes `w0 w1` | As an equation |
|---|---|---|---|
| 0 | 2305843009213693951 | Little-endian | `w0 + 256·w1` |
| 1 | 2305843009213693921 | Big-endian | `256·w0 + w1` |
| 2 | 2305843009213693907 | Second byte inverted | `w0 - 256·w1 + 65280` |

Every dispatcher publishes 72 ticket numbers and 26 receipts. A receipt is

```text
reading = salt + c1·v1 + c2·v2 + ... + c72·v72   (mod a 61-bit prime)
printed = reading >> cut                          cut is 16 to 20
```

The coefficients, salt and cut are all printed. Only the low bits of the reading are missing.

**Weakness 1: the ticket numbers keep the cross-ratio.** Each dispatcher renames tickets with
`x -> (a·x + b) / (c·x + d)` modulo `2^31 - 1`. That is a Möbius map, and every Möbius map keeps the
cross-ratio of four points unchanged:

```text
(x - a)(c - b) / ((x - b)(c - a))
```

So shared tickets can be matched between dispatchers without knowing any of the maps.

**Weakness 2: the unknowns are small.** The equations are linear, and every unknown is tiny next to a
61-bit prime: the bytes are below 256, the private values below 65536, and the missing bits below
`2^20`. Finding small solutions to linear equations is what lattice reduction does. Counting bits
shows why all three dispatchers are needed:

| Used | Bits given by the receipts | Bits unknown | Enough? |
|---|---|---|---|
| Dispatcher 0 alone | 1,106 | 72 × 16 = 1,152 | No |
| All three, matched up | 3,331 | 64 × 16 + 24 × 16 = 1,408 | Yes, by a wide margin |

## 3. Attack method

**Step 1 — Match the tickets.** Pick five tickets `a, b, c, d, e` from dispatcher 0. For every ordered
triple `p, q, r` in the other dispatcher, assume `a->p, b->q, c->r`. The cross-ratio then says exactly
where `d` and `e` must land. If both land on real tickets, the guess is right, because a random hit has
a chance of about 1 in 30 million each time. The same three pairs then place every other ticket.

Not every ticket is shared, so the five picked may include a private one. In that case nothing fits,
and the search starts again with five new tickets. This finds **64** matches with dispatcher 1 and
**64** with dispatcher 2, for the same 64 tickets, in under two seconds.

**Step 2 — Write one system.** Replace each shared value by its two bytes using the table above. That
gives 78 equations (26 from each dispatcher) in 152 small unknowns: 128 shared bytes and 24 private
values.

**Step 3 — Build the lattice.** Each equation also has an unknown error, the missing low bits. The
lattice has 231 rows: 152 for the unknowns, 78 for the primes, and one for the constants. Two details
make it work:

- Shift every unknown to be centred on zero (subtract 128 from bytes and 32768 from private values).
- Scale each column so that all the unknowns come out about the same size: bytes by `2^12`, private
  values by `2^4`, and each error by `2^(20-cut)`.

The true solution is then a very short vector in the lattice.

**Step 4 — Reduce it.** One LLL pass with `fpylll` finds the vector, and dividing out the scaling
gives all 128 bytes. BKZ was not needed. This took about three and a half minutes.

**Step 5 — Decrypt.** The key hashes the values in the order of dispatcher 0's ticket numbers:

```text
key    = SHA256( "SALT-LAKE/QUARANTINE\0" || 64 two-byte values, sorted by dispatcher 0 ticket )
seal   = HMAC-SHA256( key, "receipt\0" || dispatch || nonce )       -> check
flag   = dispatch XOR SHAKE256( "dispatch\0" || key || nonce )
```

The seal matches, which proves all 128 bytes are right before the flag is even read:

```text
seal ok: True
BYPASS{the_last_ration_off_western_avenue_8d168f7023313690cb5ae2066e48d87c}
```

**Where it can go wrong.** Sorting by another dispatcher's ticket numbers gives the right values in the
wrong order, and the seal then fails. Also note that this flag uses `BYPASS{...}`, not `BYPASS_CTF{...}`.

## 4. Script

The matching step is the key idea, and it fits in one short script
(`python3 match.py quarantine_receipts.json`):

```python
import itertools, json, random, sys

P = 2**31 - 1
T = [d["tickets"] for d in json.load(open(sys.argv[1]))["dispatchers"]]
inv = lambda x: pow(x, -1, P)

def match(A, B):
    """pairs (ticket in A, ticket in B) that name the same ration value"""
    targets = set(B)
    while True:
        a, b, c, d, e = random.sample(A, 5)
        cross = lambda x: (x - a) * (c - b) * inv((x - b) * (c - a)) % P      # cross-ratio with a, b, c
        ld, le = cross(d), cross(e)
        for p, q, r in itertools.permutations(B, 3):        # guess: a->p, b->q, c->r
            k = (r - q) * inv(r - p) % P
            def image(l):                                   # the point with the same cross-ratio
                return (p * k - l * q) * inv(k - l) % P if (k - l) % P else None
            if image(ld) in targets and image(le) in targets:
                pairs = {a: p, b: q, c: r, **{x: image(cross(x)) for x in A if x not in (a, b, c)}}
                pairs = {x: y for x, y in pairs.items() if y in targets}
                if len(pairs) >= 60:
                    return pairs

m1, m2 = match(T[0], T[1]), match(T[0], T[2])
print(len(m1), len(m2), len(m1.keys() & m2.keys()))
```

It prints `64 64 64`: the matches with each dispatcher, and how many tickets are in both. The repo has
this step and the lattice step:

- **GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/the-last-ration

Needs `fpylll`.

```bash
python3 match.py quarantine_receipts.json matches.json
python3 solve.py quarantine_receipts.json matches.json
```

## 5. Flag

```
BYPASS{the_last_ration_off_western_avenue_8d168f7023313690cb5ae2066e48d87c}
```
