"""Cordyceps_Census.csv reader (rows: type,index,value)."""
import base64, collections, csv, json, os

CENSUS = os.environ.get("CENSUS", "Cordyceps_Census.csv")

def read(path=CENSUS):
    csv.field_size_limit(10**9)
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))[1:]
    grid = [[int(c) for c in v] for t, i, v in rows if t == "grid"]
    glyphs = [g for _, g in sorted((int(i), json.loads(v)) for t, i, v in rows if t == "glyph")]
    control = json.loads(next(v for t, i, v in rows if t == "control"))
    parts = collections.defaultdict(dict)
    for t, i, v in rows:
        if t == "archive":
            layer, part, total = map(int, i.split(":"))
            parts[layer][part] = (total, v)
    layers = []
    for n in range(1, len(parts) + 1):
        p = parts[n]
        assert len(p) == p[0][0], f"layer {n} is missing a part"
        layers.append(base64.b64decode("".join(p[k][1] for k in range(len(p)))))
    return control, grid, glyphs, layers

if __name__ == "__main__":
    control, grid, glyphs, layers = read()
    print(json.dumps(control, indent=1))
    print("blanks:", sum(r.count(0) for r in grid), " glyphs:", len(glyphs), " layers:", len(layers))
