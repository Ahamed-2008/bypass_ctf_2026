---
title: "Greedy Admins"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: osint
difficulty: easy
points: 100
flag_format: "BYPASS_CTF{...}"
author: "Jack Sparrow"
---

# Greedy Admins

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

Part 2 (`lol...pay_here_.jpeg`) reuses the exact same QR image and shifts the challenge from string extraction to OSINT pivoting:

- *"The pen-holder wears many faces, and one remembers last year."* — the author/handle (`make.me.richh` / `singh.make.me.richh`) exists across multiple platforms, and an older profile/post/archive from the previous year holds the next clue.
- *"Part one gave you something to carry. Do not leave it at the gate."* — the extracted handle from Part 1 is the pivot input for Part 2.

## 3. Attack method

First, inspect Part 1 (`send_money_get_flag.jpeg`) and extract the UPI handle directly from the image header without sending any funds:

```text
Original UPI ID : singh.make.me.richh@fam
Remove surname  : singh.
Carry forward   : make.me.richh@fam
```

Submitting the stripped string in the flag wrapper yields the Part 1 flag (`BYPASS_CTF{make.me.richh@fam}`, or `BYPASS_CTF{.make.me.richh@fam}` if the separator dot is preserved).

For Part 2 (`lol...pay_here_.jpeg`), verify first that no steganography, appended metadata, or modified QR payload was added to the second image compared to Part 1:

```bash
md5sum send_money_get_flag.jpeg lol...pay_here_.jpeg
exiftool lol...pay_here_.jpeg
binwalk lol...pay_here_.jpeg
strings lol...pay_here_.jpeg | grep -iE "bypass|ctf|http|github|insta|twitter|reddit"
zbarimg lol...pay_here_.jpeg
```

With the image confirmed as a pure pivot, enumerate the handle variants (`make.me.richh` and `singh.make.me.richh`) across public platforms—Google, GitHub, Instagram, X/Twitter, Reddit, and Pastebin—using `sherlock` or `maigret` and check 2025 archives/bios/posts (e.g., Wayback Machine) for references to debt, ledgers, or Bypass CTF.

## 4. Script

No custom solver script was required for Part 1


## 5. Flag

```text
BYPASS_CTF{make.me.richh@fam}
```
