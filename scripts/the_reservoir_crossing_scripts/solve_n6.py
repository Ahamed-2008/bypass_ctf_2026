import json
from collections import Counter, defaultdict
from nb_util import decrypt_page

with open('page_6.json') as f:
    p6 = json.load(f)
j = p6['evidence'][0]['json']
leaves = j['leaves']
reps = j['replicates']

pair_vals = defaultdict(list)
for a, b, v in reps:
    if a > b:
        a, b = b, a
    pair_vals[(a, b)].append(v)

dist = {}
cnt_hist = Counter()
for p, vals in pair_vals.items():
    assert len(vals) == 7
    c = Counter(vals)
    val, mc = c.most_common(1)[0]
    cnt_hist[mc] += 1
    dist[p] = val

print("Mode count histogram:", dict(cnt_hist))

# Reconstruct tree by merging clusters in increasing height order
parent = {l: l for l in leaves}
members = {l: [l] for l in leaves}

def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x

merges = []
# Group pairs by height
by_h = defaultdict(list)
for (a, b), h in dist.items():
    by_h[h].append((a, b))

for h in sorted(by_h.keys()):
    pairs = by_h[h]
    # All pairs at height h should connect exactly two distinct existing clusters
    # Check that all pairs merge the same pair of roots
    roots_seen = set()
    for a, b in pairs:
        ra, rb = find(a), find(b)
        assert ra != rb, f"Conflict at h={h}: {a},{b} already merged"
        roots_seen.add((min(ra, rb), max(ra, rb)))
    assert len(roots_seen) == 1, f"Multiple merges at same height {h}: {roots_seen}"
    ra, rb = next(iter(roots_seen))
    # Verify ALL cross-cluster pairs equal h
    assert len(pairs) == len(members[ra]) * len(members[rb]), f"Incomplete clique at h={h}"
    new_m = sorted(members[ra] + members[rb])
    parent[rb] = ra
    members[ra] = new_m
    del members[rb]
    merges.append((h, new_m))

assert len(merges) == len(leaves) - 1
ans = ";".join(f"{h}:{','.join(m)}" for h, m in merges)
print(f"Solved! {len(merges)} merges. Preview:", ans[:120] + "...")

p7 = decrypt_page(7, ans)
print("\n--- PAGE 7 ---")
print(p7[:2000])
if len(p7) > 2000:
    print(f"... (total length {len(p7)})")
