import json
from nb_util import decrypt_page

with open('page_14.json') as f:
    p14 = json.load(f)
j = p14['evidence'][0]['json']
syms = j['symbols']
terms = j['terminals']
leaf_c = j['leaf_costs']
rules = j['rules']
root = j['root']
N = len(terms)

# Base case: dp[i][i][sym] = (cost, str)
dp = [[{} for _ in range(N)] for _ in range(N)]
for i, t in enumerate(terms):
    for s in syms:
        dp[i][i][s] = (leaf_c[s][t], f"{s}({t})")

# Rules grouped by nothing, just iterate over rules (only ~45 rules!)
for length in range(2, N + 1):
    for i in range(N - length + 1):
        end = i + length - 1
        cell = dp[i][end]
        for mid in range(i, end):
            left_cell = dp[i][mid]
            right_cell = dp[mid + 1][end]
            for par, lsym, rsym, rcost in rules:
                if lsym in left_cell and rsym in right_cell:
                    lc, ls = left_cell[lsym]
                    rc, rs = right_cell[rsym]
                    tc = lc + rc + rcost
                    if par not in cell or tc < cell[par][0]:
                        cell[par] = (tc, f"{par}({ls},{rs})")
                    elif tc == cell[par][0]:
                        cand = f"{par}({ls},{rs})"
                        if cand < cell[par][1]:
                            cell[par] = (tc, cand)

cost, tree = dp[0][N - 1][root]
ans = f"{cost}|{tree}"
print("Canonical answer:", ans)

p15 = decrypt_page(15, ans)
print("\n--- PAGE 15 ---")
print(p15[:2000])
if len(p15) > 2000:
    print(f"... (total length {len(p15)})")
