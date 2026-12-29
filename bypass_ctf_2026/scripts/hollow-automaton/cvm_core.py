"""Hollow_Automaton.cvm container reader: "CVM3" magic, then tag[4] | length:u32be | body."""
import os, struct

CVM = os.environ.get("CVM", "Hollow_Automaton.cvm")

def sections(path=CVM):
    data = open(path, "rb").read()
    assert data[:4] == b"CVM3", "not a CVM3 file"
    out, o = {}, 4
    while o < len(data):
        n = struct.unpack(">I", data[o+4:o+8])[0]
        out[data[o:o+4]] = data[o+8:o+8+n]
        o += 8 + n
    return out

if __name__ == "__main__":
    s = sections()
    for tag, body in s.items():
        print(tag.decode(), len(body))
    print("\n" + s[b"HEAD"].decode())
