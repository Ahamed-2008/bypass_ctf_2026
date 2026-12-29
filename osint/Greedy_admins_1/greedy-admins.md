---
title: "Greedy Admins (Part 1)"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: osint
difficulty: easy
points: 150
flag_format: "BYPASS_CTF{...}"
author: "Jack Sparrow"
---

# Greedy Admins (Part 1)

## 1. Problem

**Greedy Admins?** (two-part challenge: `send_money_get_flag.jpeg` and `lol...pay_here_.jpeg`)

> *Everything at the last checkpoint has a price, and the traders swear the admins are the ones who keep the till.*
>
> *05 - a hint | 10 - an accurate hint | 20 - the flag*
>
> *Maybe they are greedy. Maybe the till has been empty all along, and all they ever wanted was for you to look up from it.*
>
> *What leaves your hand does not come back. What you give is yours to choose, and if you give, sign it with the name of your people.*
>
> *Have you missed anythingg???*
>
> *Every trader gives a discount to the ones who look at what already sits in front of them. A screen is not only a window. Ask what it is made of.*
>
> *Mind the name. A name that is spoken aloud is never the same as a name that is carried away. The username must not be ignored, yet the owner of this one would rather you forgot the part of him that was handed down from his family, and the road that starts where the name ends belongs to what you carry out as much as the name itself does. Add nothing, change nothing, take away only what he asks to be forgotten.*
>
> *Note-Money is non-refundable...*

The file is an 884 × 998 image of a payment QR code with a UPI ID printed above it.

## 2. Logic — how to find the weakness

The price list invites you to pay for the flag. There is no payment check anywhere, so paying is the
trap. The rest of the prompt says where to look and what to do with what you find:

| Phrase | What it means |
|---|---|
| *"Maybe the till has been empty all along ... look up from it"* | Do not pay. Look **up**, to the text above the QR code |
| *"look at what already sits in front of them"* | The answer is printed on the image, not hidden in it |
| *"The username must not be ignored"* | The useful text is the username in the UPI ID |
| *"the part of him that was handed down from his family"* | His **surname**, which has to go |
| *"the road that starts where the name ends"* | The part after the name, `@fam`, which has to stay |
| *"Add nothing, change nothing"* | Keep the odd spelling, including the double `h` |

The UPI ID at the top of the image is:

```text
singh.make.me.richh@fam
```

`singh` is a family name. Everything else is the username and its handle.

## 3. Attack method

**Step 1 — Read the ID.** Open `send_money_get_flag.jpeg` and copy the UPI ID printed above the QR
code. No money is sent.

**Step 2 — Apply the instructions.** Take away the surname and keep the rest exactly as written:

```text
UPI ID          : singh.make.me.richh@fam
Remove surname  : singh.
Left to submit  : make.me.richh@fam
```

**Step 3 — Submit.** In the flag wrapper this is `BYPASS_CTF{make.me.richh@fam}`, which was accepted.
The dot after the surname goes with it.

**Where it can go wrong.** There are four natural ways to edit the ID, and only one fits every hint:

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
