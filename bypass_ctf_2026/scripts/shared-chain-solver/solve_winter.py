"""Winter Protocol. Usage: python3 solve_winter.py Winter_Protocol.txt [dump_dir]"""
import base64, functools, json, sys
from chain_runner import as_files, keystream_open, run

lines = open(sys.argv[1]).read().split("\n")
head = json.loads(lines[0])
records = {int(s): base64.b85decode(c) for s, c in (l.split("|", 1) for l in lines[1:] if "|" in l)}


def dispatch():
    """best-reward path through the layered graph within budget; one glyph per layer"""
    layers = head["layers"]

    @functools.lru_cache(None)
    def best(i, node, budget):
        if i == len(layers):
            return 0, ()
        top = None
        for src, dst, cost, reward in layers[i]:
            if src == node and cost <= budget:
                rest = best(i + 1, dst, budget - cost)
                if rest:
                    c = (reward + rest[0], (dst,) + rest[1])
                    if top is None or c[0] > top[0] or (c[0] == top[0] and c[1] < top[1]):
                        top = c
        return top
    return "".join(head["glyphs"][i][d] for i, d in enumerate(best(0, 0, head["budget"])[1]))


def parse(plain):
    return [(c["record"], c["specification"], as_files(c["observations"])) for c in json.loads(plain)["cases"]]


d = dispatch()
print("dispatch:", d)
run(len(records), d, lambda n, prev: keystream_open(b"WP", n, prev, records[n]), parse, *sys.argv[2:3])
