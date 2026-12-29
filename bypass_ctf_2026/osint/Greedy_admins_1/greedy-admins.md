---
title: "Greedy Admins (Part 1)"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: osint
difficulty: easy
points: 100
flag_format: "BYPASS_CTF{...}"
author: "Jack Sparrow"
---

# Greedy Admins (Part 1)

## 1. Problem

**Greedy Admins** (two-part challenge: `send_money_get_flag.jpeg` and `lol...pay_here_.jpeg`)

## 2. Logic — how to find the weakness

Part 1 presents a payment QR code (`send_money_get_flag.jpeg`) with a price table (`05` for a hint, `10` for an accurate hint, `20` for the flag) and a note that money is non-refundable. There is no real payment gate or backend verification—the entire mechanism is a misdirection. The prompt explicitly gives it away:

- *"Maybe the till has been empty all along, and all they ever wanted was for you to look up from it."*
- *"Every trader gives a discount to the ones who look at what already sits in front of them. A screen is not only a window. Ask what it is made of."*
- *"The username must not be ignored, yet the owner of this one would rather you forgot the part of him that was handed down from his family, and the road that starts where the name ends belongs to what you carry out as much as the name itself does. Add nothing, change nothing, take away only what he asks to be forgotten."*

The UPI ID rendered right at the top of the image is:

```text
singh.make.me.richh@fam
```

Removing only the family name (`singh`) and keeping the rest verbatim—including the double `h` and the `@fam` domain suffix—gives the Part 1 payload (`make.me.richh@fam`).

## 3. Attack method

First, inspect Part 1 (`send_money_get_flag.jpeg`) and extract the UPI handle directly from the image header without sending any funds:

```text
Original UPI ID : singh.make.me.richh@fam
Remove surname  : singh.
Carry forward   : make.me.richh@fam
```

Submitting the stripped string in the flag wrapper yields the accepted Part 1 flag, `BYPASS_CTF{make.me.richh@fam}`. The separator dot after the surname goes with it.

| Reading | Result | Why |
|---|---|---|
| Drop `singh` only | `.make.me.richh@fam` | Leaves a stray separator |
| Drop `@fam` as well | `make.me.richh` | "The road that starts where the name ends" is part of the answer |
| Correct the spelling | `make.me.rich@fam` | "Add nothing, change nothing" |
| Drop `singh.` | `make.me.richh@fam` | Fits every hint, and was accepted |

**Scope.** This writeup covers Part 1. Part 2 was not solved. Its image, `lol...pay_here_.jpeg`,
is byte-for-byte the same file as Part 1's (MD5 `ff696045bf9bc7d68247f922df60e5ba`), so there is
nothing extra hidden in it, and the next step has to come from the prompt.

## 4. Script

None needed. The ID is printed at the top of the image. To confirm the two images match:

```bash
md5sum send_money_get_flag.jpeg lol...pay_here_.jpeg
```

## 5. Flag

```text
BYPASS_CTF{make.me.richh@fam}
```
