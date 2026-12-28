import json
from itertools import combinations
from nb_util import decrypt_page

with open('page_8.json') as f:
    p8 = json.load(f)
j = p8['evidence'][0]['json']
items = j['items']
print("Keys:", list(j.keys()), "n_items:", len(items))
for k in j:
    if k != 'items':
        print(k, j[k])

total_mass = j['total_mass']
total_flux = j['total_flux']
counts = j['class_counts']

by_class = {c: [] for c in range(len(counts))}
for it in items:
    by_class[it['class']].append(it)
for c in sorted(by_class):
    print(f"Class {c}: {len(by_class[c])} items, need {counts[c]}")

# Split classes into two groups to balance combinations!
from math import comb
sizes = [(c, comb(len(by_class[c]), counts[c])) for c in sorted(by_class)]
print("Combs per class:", sizes)

# Left: classes 0, 1, 2 (or balanced)
left_cls = [0, 1]
right_cls = [2, 3, 4]
l_est = 1
for c in left_cls: l_est *= comb(len(by_class[c]), counts[c])
r_est = 1
for c in right_cls: r_est *= comb(len(by_class[c]), counts[c])
print(f"L={l_est}, R={r_est}")

def gen_combos(cls_list):
    combos = [(0, 0, ())]
    for c in cls_list:
        nxt = []
        pool = by_class[c]
        k = counts[c]
        for cm, cf, cids in combos:
            for pick in combinations(pool, k):
                pm = cm + sum(x['mass'] for x in pick)
                pf = cf + sum(x['flux'] for x in pick)
                pids = cids + tuple(x['id'] for x in pick)
                nxt.append((pm, pf, pids))
        combos = nxt
    return combos

# Balance by putting one class on left if needed:
# Try all partitions of 5 classes into 2 subsets to minimize max(L, R)
best_part = None
best_max = float('inf')
all_c = sorted(by_class)
for mask in range(1, 1 << len(all_c)):
    lc = [c for i, c in enumerate(all_c) if mask & (1 << i)]
    rc = [c for i, c in enumerate(all_c) if not (mask & (1 << i))]
    le = 1
    for c in lc: le *= comb(len(by_class[c]), counts[c])
    re = 1
    for c in rc: re *= comb(len(by_class[c]), counts[c])
    if max(le, re) < best_max:
        best_max = max(le, re)
        best_part = (lc, rc, le, re)
print("Best partition:", best_part)
left_cls, right_cls, _, _ = best_part

left_map = {}
for m, f, ids in gen_combos(left_cls):
    left_map[(m, f)] = ids

found = []
for m, f, ids in gen_combos(right_cls):
    need = (total_mass - m, total_flux - f)
    if need in left_map:
        sel = sorted(left_map[need] + ids)
        found.append(sel)

assert len(found) == 1, f"Expected 1 match, got {len(found)}"
ans = ','.join(found[0])
print("Answer:", ans)

p9 = decrypt_page(9, ans)
print("\n--- PAGE 9 ---")
print(p9[:2000])
if len(p9) > 2000:
    print(f"... (total length {len(p9)})")
