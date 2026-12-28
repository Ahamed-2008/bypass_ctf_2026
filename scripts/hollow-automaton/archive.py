"""ARCV handling: decrypt a layer, split its records, store answers.

keystream = SHAKE256("HA" || layer:u32be || previous answers joined by LF), then zlib.
Files are read from / written to the current directory (run_all.sh uses ./work).
"""
import base64, hashlib, json, os, struct, zlib
from cvm_core import sections

_b, _o, C = sections()[b"ARCV"], 0, []
while _o < len(_b):
    _n = struct.unpack(">I", _b[_o:_o+4])[0]
    C.append(_b[_o+4:_o+4+_n]); _o += 4 + _n

def op(i, prev):
    c = C[i-1]
    ks = hashlib.shake_256(b"HA" + struct.pack(">I", i) + prev.encode()).digest(len(c))
    return zlib.decompress(bytes(x ^ y for x, y in zip(c, ks)))

def go(i, prev):
    """open layer i and write each record to s<i>_<n>.SPEC / .DATA"""
    r, o, n = op(i, prev), 4, 0
    while o < len(r):
        tag = r[o:o+4]; size = struct.unpack(">I", r[o+4:o+8])[0]; body = r[o+8:o+8+size]
        n += tag == b"SPEC"
        open(f"s{i}_{n}.{tag.decode()}", "wb").write(body)
        if tag == b"SPEC":
            print(f"    layer {i}.{n}: " + body.decode().split("\n")[0])
        o += 8 + size

def _data(i, n): return json.load(open(f"s{i}_{n}.DATA"))
def load(i, n): return {f["name"]: f.get("json", f) for f in _data(i, n)}
def raw(i, n):
    return {f["name"]: base64.b64decode(f["base64"]) if "base64" in f else f.get("text", f.get("json"))
            for f in _data(i, n)}

def answers(): return json.load(open("ans.json")) if os.path.exists("ans.json") else {}
def save(i, n, a):
    d = answers(); d[f"{i}_{n}"] = a; json.dump(d, open("ans.json", "w"), indent=1)

def nxt(i):
    """open layer i using both answers of layer i-1; raises zlib.error if either is wrong"""
    d = answers(); go(i, d[f"{i-1}_1"] + "\n" + d[f"{i-1}_2"])

if __name__ == "__main__":
    go(1, open("dispatch.txt").read())
