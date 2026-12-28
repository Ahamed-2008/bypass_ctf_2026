# BYPASS CTF 2025 — Write-ups

Submission-style write-ups for the challenges solved in these sessions (Dec 2026).

| Challenge | Category | Write-up | Scripts |
|---|---|---|---|
| The Last Ration | crypto | [md](writeup-the-last-ration.md) | [scripts/palimpsest-index__last-ration__winter-protocol/](scripts/palimpsest-index__last-ration__winter-protocol/) (`match.py`, `solve.py`) |
| Palimpsest Index | forensics | [md](writeup-palimpsest-index.md) | [same folder](scripts/palimpsest-index__last-ration__winter-protocol/) (`parse.py`, `chain.py`, `tree.py`) |
| Winter Protocol | crypto | [md](writeup-winter-protocol.md) | [same folder](scripts/palimpsest-index__last-ration__winter-protocol/) (`solvers.py`, `driver.py`) |
| Palimpsest (Field Cipher Machine) | crypto | [md](writeup-palimpsest-machine.md) | [scripts/palimpsest-machine/](scripts/palimpsest-machine/) (`solve.py`) |
| AES-GCM Nonce Reuse Forgery | crypto | [md](writeup-aes-gcm-nonce-reuse.md) | [scripts/aes-gcm-nonce-reuse/](scripts/aes-gcm-nonce-reuse/) (`forge.py`, `solve.py`, `variants.py`) |
| Boston Ash Archive | forensics | [md](writeup-boston-ash-archive.md) | [scripts/boston-ash__obsidian-lattice/](scripts/boston-ash__obsidian-lattice/) |
| Obsidian Lattice | crypto | [md](writeup-obsidian-lattice.md) | [same folder](scripts/boston-ash__obsidian-lattice/) (`lib*.py`, `r1..r19.py`) |

## Flags

```
BYPASS{the_last_ration_off_western_avenue_8d168f7023313690cb5ae2066e48d87c}
BYPASS_CTF{DISPATCH-DA1A39E06F54B507FA8DF85514F6775DDE6CC6230B467659}
BYPASS_CTF{winter_protocol_ab5a310c75cfd31b3c68c296e79018fb}
BYPASS_CTF{the_quill_remembers_which_way_it_last_turned}
BYPASS_CTF{053407e2800721e405e47803e978b8a6}
BYPASS_CTF{c1nd3r5_c4nn07_8ury_7ru7h}
BYPASS_CTF{obsidian_lattice_585116ffe1087faf5185db9c00b2f23a}
```

## About the scripts

The `scripts/` subfolders hold the **actual solver code**, recovered verbatim from the
solve-session transcripts (the original scratch directories on disk were cleared). Two
important caveats:

- **They are as-run, not cleaned up.** Many challenges were solved iteratively, so a
  folder may contain dozens of stepping-stone scripts (`r1.py`…`r19.py`, `an.py`,
  `lin.py`, etc.) alongside the headline solver. Names are the originals.
- **They reference challenge inputs that are no longer on disk** (the `Downloads/`
  files and session scratch paths). To rerun, point them at the corresponding
  challenge files and adjust the hard-coded paths. The AES-GCM `solve.py`/`forge.py`
  are the most self-contained; the chain solvers expect their challenge JSON/img.

Three challenges shared one session, so their scripts live in one combined folder:
`scripts/palimpsest-index__last-ration__winter-protocol/`.

## Notes

- Methods are reconstructed from the solve sessions; where an algorithm is standard
  (the AES-GCM forbidden attack) the write-up also inlines a clean runnable version.
- **Rules caveat:** the BYPASS CTF 2025 organizers announced that AI automation to
  solve/submit challenges was prohibited in the live event. These write-ups are for
  personal/educational documentation — do not submit them as hand-solved work without
  clearing it with the organizers first.
