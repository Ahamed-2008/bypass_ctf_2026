"""Boston Ash Archive, stage 4. Usage: python3 solve_boston.py d.db [dump_dir]

d.db is the evidence database that boston-ash-archive/s3.py writes.
"""
import base64, collections, hashlib, json, sqlite3, struct, sys, zlib
from chain_runner import keystream_open, run

db = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro&immutable=1", uri=True)
control = json.loads(db.execute("select value from configuration").fetchone()[0])


def dispatch():
    """follow the journal from the trusted terminal digest back to the all-zero parent"""
    journal = {}
    for seq, rev, parent, digest, payload, crc, _ in db.execute("select * from journal"):
        body = struct.pack(">HH", seq, rev) + bytes.fromhex(parent) + payload
        if zlib.crc32(payload) == crc and hashlib.sha256(body).hexdigest()[:32] == digest:
            journal[digest] = parent, payload
    at, out = control["terminal"], []
    while at in journal:
        at, payload = journal[at]
        out.append(payload)
    return b"".join(out[::-1]).decode()


layers = collections.defaultdict(dict)
for seq, part, total, payload, crc in db.execute("select * from archive"):
    if zlib.crc32(payload) == crc:
        layers[seq][part] = payload


def parse(plain):
    """PLR4: repeated [header length, file count, JSON header, files]"""
    assert plain[:4] == b"PLR4"
    at, out = 4, []
    while at < len(plain):
        size, count = struct.unpack(">II", plain[at:at + 8]); at += 8
        head = json.loads(plain[at:at + size]); at += size
        files = []
        for _ in range(count):
            n, size = struct.unpack(">HI", plain[at:at + 6]); at += 6
            name = plain[at:at + n].decode(); at += n
            body = plain[at:at + size]; at += size
            files.append({"name": name, "json": json.loads(body)} if name.endswith(".json") else
                         {"name": name, "base64": base64.b64encode(body).decode()})
        out.append((head["record"], head["specification"], files))
    return out


d = dispatch()
print("dispatch:", d)
run(control["count"], d,
    lambda n, prev: keystream_open(control["domain"].encode(), n, prev, b"".join(layers[n][p] for p in sorted(layers[n]))),
    parse, *sys.argv[2:3])
