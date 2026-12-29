---
title: "Greyhaven: The Last Evacuation"
ctf: "BYPASS CTF 2026-27"
date: 2026-12-28
category: forensics
difficulty: unlisted
points: 150
flag_format: "BYPASS_CTF{RUN-XXXXXXXXXX_ACK-XXXXXXXXXX_AK-XXXXXXXXXX_CL-XXXXXXXXXX}"
author: "4N5H-007"
---

# Greyhaven: The Last Evacuation

## 1. Problem

**Greyhaven: The Last Evacuation** (one ZIP: `Greyhaven_The_Last_Evacuation.zip`)

> *The quarantine zone of Greyhaven fell silent on September 17, 2034.*
>
> *In the final hours before its collapse, an evacuation register was transmitted through the last operational relay. When the survivors returned, the original records were missing, and the recovered copies contradicted one another.*
>
> *Thirteen collections of digital evidence remain scattered across abandoned systems. Reconstruct the events, distinguish authentic records from misleading artifacts, and uncover what really survived the evacuation.*
>
> *Not everything that survived can be trusted.*
>
> *Answer the four investigation questions provided in the README to reconstruct the flag.*

The ZIP contains thirteen evidence collections. The README asks for four identifiers from the same successfully closed case: the export run, relay acknowledgement, archive key, and closure ID.

## 2. Logic — how to find the weakness

The dispatch report gives a narrow starting point: a west-gate evacuation packet issued between **19:28:55 and 19:29:20 UTC**, inclusive, with a seal ending in `7C2F`. Three issued dispatches fit. Each leads to a plausible export commit, so the dispatch window alone leaves the case open.

| Evidence | What to match | What establishes the next link |
|---|---|---|
| 01–03: Dispatch, badge reader, workstation | Dispatch, full seal, session, and workstation | A verified login with a valid active badge and an export commit within 120 seconds |
| 04–07: Mail, browser, scanner, relay | Message-ID, download GUID, station, and capture ID | An accepted message, completed download, final scan, and recorder ACK |
| 08–10: Recorder, journal, fragments | Volume, record tag, capture ID, journal reference, bundle, and revision | A committed archive transaction and a byte-for-byte SHA-256 match |
| 11–13: Catalogue, sealed ZIP, reviews | Archive key, revision, manifest ID, and member hash | The latest verified snapshot at or before blackout, accepted by both reviewers under one closure ID |

The trap is that success at one stage proves only that stage. A recorder ACK confirms the local write. The archive journal can still roll it back. Even a verified archive copy needs both reviewers to accept the exact same ZIP member.

## 3. Attack method

**Stage 1 — the dispatch and export.** Start with the issued rows that match the incident report. Keep reader events marked both `GRANTED` and `VERIFIED`, then confirm the badge was active at login. Match the workstation journal by dispatch, session, and workstation. Subtract the signed `local_minus_utc` offset and keep export commits from login through 120 seconds after it.

For `DS-224E33C1DD`, session `SS-F30D92BCCF` logged in at **19:29:19 UTC**. Workstation `W-1642` was 42 seconds behind UTC, so its local commit at `19:29:07` was really **19:29:49 UTC**, 30 seconds after login. That gives `RUN-19B7067568`.

**Stage 2 — the receipt and relay.** Read the accepted relay mail for that run and strip the angle brackets from its Message-ID. Join the browser visit to its downloads on `visit_id` and keep the HTTP 200 visit with a `COMPLETE` download. Read the matching station and GUID from the PNG text fields, keep the `FINAL` scan, and match its capture ID and station to an ACK from the recorder in the PCAP.

```text
MID-C987D7F5AE@relay.qz.invalid
  -> DL-2830B5793CD705BD
  -> SCAN-FD31 / CAP-F69D7BBA0C
  -> ACK-59B72360AA
```

**Stage 3 — the archive and closure.** Match the ACK's volume, record tag, and capture ID to the FAT12 recorder file `R001F.REC`. It gives record `REC-498A4C4B2F` and journal reference `JR-9A589E77BF`. The journal has staged and rolled-back rows for those same identifiers. The committed row is `TX-144084BA9D`, for bundle `BND-FD06446135`, revision **10**.

Each of the three fragment indexes has two candidates. Concatenate one candidate from each index in order and compare the SHA-256 of the raw bytes to the committed digest. One of the eight combinations matches.

```text
frag-14EABD5BEAAA.bin + frag-EDC046C04813.bin + frag-75D4545E8059.bin
SHA-256: 6771f4868c4a084a32f1abaf94e0f71dcc223d04d4d80965c5f69f951312ab37
archive_key: AK-6D62D1450D
```

Look up that key and revision in the backup catalogue. The latest verified snapshot at or before the **20:00:00 UTC** blackout was created at **19:31:27 UTC**. Hash the raw bytes of its ZIP member, `M-CC6B1CD9.json`, before reading manifest `MAN-4D43AA2C13`. It contains **28 entries**. Both `MEDICAL_REVIEW` and `GATE_REVIEW` marked that exact manifest hash `ACCEPTED` under `CL-0B39B69950`.

**Where it can go wrong.** The 84-entry register passes the archive checks, but its gate reviews were withdrawn. Another matching run has a final scan, an ACK, and a local recorder commit, but its archive transaction never committed. For the accepted run, taking the newest catalogue row would also pick the wrong copy, since a later verified snapshot was created after blackout.

**Integrity check.** The handout's `SHA256SUMS.txt` matched the evidence files. Its entry for `README.md` differed from the supplied README. The committed document and sealed ZIP member each passed their separate digest checks.

## 4. Script

As an example, this is the fragment step from stage 3. It tries the eight combinations and prints the one
that matches the committed hash:

```python
import csv, hashlib, io, itertools, json, sys, zipfile

case = zipfile.ZipFile(sys.argv[1])
files = {n.rsplit("/", 1)[-1]: n for n in case.namelist()}
read = lambda name: case.read(files[name])
committed = "6771f4868c4a084a32f1abaf94e0f71dcc223d04d4d80965c5f69f951312ab37"      # from TX-144084BA9D

candidates = {}
for row in csv.DictReader(io.StringIO(read("recovery_catalog.csv").decode())):
    if (row["bundle_id"], row["revision"]) == ("BND-FD06446135", "10"):
        candidates.setdefault(int(row["fragment_index"]), []).append(row["filename"])
for names in itertools.product(*(candidates[i] for i in sorted(candidates))):
    document = b"".join(map(read, names))
    if hashlib.sha256(document).hexdigest() == committed:
        print(names, json.loads(document)["archive_key"])
```

```text
('frag-14EABD5BEAAA.bin', 'frag-EDC046C04813.bin', 'frag-75D4545E8059.bin') AK-6D62D1450D
```

The full solver follows all thirteen collections and prints the flag:

**GitHub:** https://github.com/Ahamed-2008/bypass_ctf_2026/tree/main/scripts/greyhaven-the-last-evacuation-scripts

```bash
python3 solve.py /path/to/Greyhaven_The_Last_Evacuation.zip
```

## 5. Flag

```text
BYPASS_CTF{RUN-19B7067568_ACK-59B72360AA_AK-6D62D1450D_CL-0B39B69950}
```
