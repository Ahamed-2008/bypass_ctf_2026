import json
from collections import Counter
from nb_util import decrypt_page

with open('page_9.json') as f:
    p9 = json.load(f)
ev = {e['name']: e['json'] for e in p9['evidence']}
left = ev['left-register.json']['records']
right = ev['right-register.json']['records']
print(f"left={len(left)}, right={len(right)}")
D = 5

# Find axis mapping (kr -> (kl, s, off))
axis_cands = []
for kr in range(D):
    best = []
    for kl in range(D):
        for s in (1, -1):
            cnt = Counter()
            for rr in right:
                rv = rr['signature'][kr]
                for lr in left:
                    cnt[rv - s * lr['signature'][kl]] += 1
            off, mc = cnt.most_common(1)[0]
            if mc >= 10:
                best.append((mc, kr, kl, s, off))
    print(f"kr={kr}: {best}")
    axis_cands.append(best[0])

# Verify bijection on kl
mapping = {}
for mc, kr, kl, s, off in axis_cands:
    mapping[kr] = (kl, s, off)
assert len({v[0] for v in mapping.values()}) == D

# Match records
matches = []
for lr in left:
    ls = lr['signature']
    expected = [mapping[kr][1] * ls[mapping[kr][0]] + mapping[kr][2] for kr in range(D)]
    cands = []
    for rr in right:
        rs = rr['signature']
        agree = sum(1 for kr in range(D) if rs[kr] == expected[kr])
        if agree >= 4:
            cands.append((agree, rr['id']))
    assert len(cands) == 1, f"Left {lr['id']} matched {cands}"
    matches.append((lr['id'], cands[0][1]))

matches.sort()
# Verify right IDs are unique
assert len({r for _, r in matches}) == len(right)
ans = ','.join(f"{l}:{r}" for l, r in matches)
print("Answer:", ans)

p10 = decrypt_page(10, ans)
print("\n--- PAGE 10 ---")
print(p10[:2000])
if len(p10) > 2000:
    print(f"... (total length {len(p10)})")
