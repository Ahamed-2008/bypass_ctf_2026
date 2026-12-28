import base64
import csv
import hashlib
import os
import struct
import sys
import zlib

csv.field_size_limit(sys.maxsize)

RESTORED_CSV = os.environ.get("WLF_RESTORED_CSV", "WLF_Roll_Call_restored.csv")
SEQ_DIR = os.environ.get("WLF_SEQ_DIR", ".")


def load_archives(restored_csv=RESTORED_CSV):
    archives = {}
    with open(restored_csv, "r", encoding="utf-8") as f:
        r = csv.reader(f)
        next(r)
        for t, idx, val in r:
            if t == "archive":
                seq, part, _tot = map(int, idx.split(":"))
                archives.setdefault(seq, {})[part] = val
    return archives


def decrypt_seq(seq, prev_str, restored_csv=RESTORED_CSV):
    archives = load_archives(restored_csv)
    parts = archives[seq]
    b64 = "".join(parts[p] for p in sorted(parts))
    ct = base64.b64decode(b64)
    seed = b"WC" + struct.pack(">I", seq) + prev_str.encode("utf-8")
    stream = hashlib.shake_256(seed).digest(len(ct))
    raw = bytes(c ^ s for c, s in zip(ct, stream))
    return zlib.decompress(raw).decode("utf-8")


def save_seq_csv(seq, plain, seq_dir=SEQ_DIR):
    os.makedirs(seq_dir, exist_ok=True)
    path = os.path.join(seq_dir, f"wc_seq{seq}.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write(plain)
    return path


def parse_seq(seq, seq_dir=SEQ_DIR):
    path = os.path.join(seq_dir, f"wc_seq{seq}.csv")
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))
