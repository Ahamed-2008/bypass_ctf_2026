import csv
import hashlib
import json
import os
import struct
import sys

csv.field_size_limit(sys.maxsize)

CSV_PATH = os.environ.get("WLF_CSV", "WLF_Roll_Call.csv")
CACHE_PATH = os.environ.get("WLF_CACHE", "cache.json")


def load_rows(csv_path=CSV_PATH):
    rows = {}
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)
        for t, num, data in reader:
            rows[(t, int(num))] = data
    return rows


def load_cache(cache_path=CACHE_PATH):
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"pages": {}, "results": {}}


def save_cache(cache, cache_path=CACHE_PATH):
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2)


def decrypt_page(rows, page_num, prev_result):
    canon = json.dumps(prev_result, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    key = hashlib.sha256(canon).digest()
    meta = json.loads(rows[("sealed", page_num)])
    nonce = bytes.fromhex(meta["nonce"])
    ct = bytes.fromhex(meta["ciphertext"])
    stream = bytearray()
    counter = 0
    while len(stream) < len(ct):
        block = hashlib.blake2b(nonce + struct.pack(">I", counter), key=key, digest_size=32).digest()
        stream.extend(block)
        counter += 1
    pt = bytes(c ^ s for c, s in zip(ct, stream[: len(ct)]))
    digest = hashlib.sha256(pt).hexdigest()
    if digest != meta["digest"]:
        raise ValueError(f"Digest mismatch on page {page_num}: got {digest}, expected {meta['digest']}")
    return pt.decode("utf-8")


def record_and_next(page_num, result, csv_path=CSV_PATH, cache_path=CACHE_PATH):
    rows = load_rows(csv_path)
    cache = load_cache(cache_path)
    cache["results"][str(page_num)] = result
    nxt = decrypt_page(rows, page_num + 1, result)
    cache["pages"][str(page_num + 1)] = nxt
    save_cache(cache, cache_path)
    return nxt
