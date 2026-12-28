import json
from nb_util import decrypt_page

with open('page_11.json') as f:
    p11 = json.load(f)
j = p11['evidence'][0]['json']
w = j['weights']
cap = j['capacity']
N = len(w)
bad = [0] * N
for u, v in j['incompatibilities']:
    bad[u] |= (1 << v)
    bad[v] |= (1 << u)

FULL = (1 << N) - 1
valid_bins = []
bin_tuple = {}
for mask in range(1, FULL + 1):
    # Quick weight & incompat check
    s = 0
    ok = True
    m = mask
    items = []
    while m:
        lsb = m & -m
        i = lsb.bit_length() - 1
        s += w[i]
        if s > cap or (bad[i] & mask):
            ok = False
            break
        items.append(i)
        m ^= lsb
    if ok:
        valid_bins.append(mask)
        bin_tuple[mask] = tuple(items)

print(f"N={N}, valid_bins={len(valid_bins)}")

# Group valid bins by their lowest set bit for canonical ordering!
by_lsb = [[] for _ in range(N)]
for b in valid_bins:
    lsb = (b & -b).bit_length() - 1
    by_lsb[lsb].append(b)

# DP: memoize min bins for each mask first
INF = N + 1
min_k = [INF] * (FULL + 1)
min_k[0] = 0
for mask in range(1, FULL + 1):
    lsb = (mask & -mask).bit_length() - 1
    best = INF
    for b in by_lsb[lsb]:
        if (b & mask) == b:
            cand = 1 + min_k[mask ^ b]
            if cand < best:
                best = cand
    min_k[mask] = best

K = min_k[FULL]
print(f"Minimum containers: {K}")

# Now find lexicographically smallest complete vector of bins achieving K!
# Because the container containing item 0 MUST be the first container (sorted lex),
# the container containing the smallest remaining item MUST be the next container!
# So we can greedily choose the lex smallest bin b containing lsb(mask) such that 1 + min_k[mask ^ b] == min_k[mask].
bins = []
cur = FULL
while cur:
    lsb = (cur & -cur).bit_length() - 1
    target = min_k[cur]
    cands = []
    for b in by_lsb[lsb]:
        if (b & cur) == b and 1 + min_k[cur ^ b] == target:
            cands.append((bin_tuple[b], b))
    cands.sort()
    best_t, best_b = cands[0]
    bins.append(best_t)
    cur ^= best_b

# Verify
assert len(bins) == K
ans = f"{K}|{';'.join(','.join(map(str, b)) for b in bins)}"
print("Canonical answer:", ans)

p12 = decrypt_page(12, ans)
print("\n--- PAGE 12 ---")
print(p12[:2000])
if len(p12) > 2000:
    print(f"... (total length {len(p12)})")
