import json
from nb_util import decrypt_page

with open('page_4.json') as f:
    p4 = json.load(f)
j = p4['evidence'][0]['json']
jobs = j['jobs']
crews = j['crews']
fees = j['fees']
init_t = j['initial_travel']
xf_t = j['transfer_time']
xf_f = j['transfer_fee']
tchg = j['travel_charge']

C = len(crews)
J = len(jobs)

def rig_mask(s, f):
    # [s, f)
    return ((1 << f) - 1) ^ ((1 << s) - 1)

crew_pairs = []
for c in range(C):
    pairs = []
    ready = crews[c]['ready']
    for j1 in range(J):
        f1_fee = fees[c][j1]
        if f1_fee is None:
            continue
        it = init_t[c][j1]
        s1 = max(jobs[j1]['earliest'], ready + it)
        fin1 = s1 + jobs[j1]['duration']
        if fin1 > jobs[j1]['latest_finish']:
            continue
        rm1 = rig_mask(s1, fin1) if jobs[j1]['equipment'] else 0
        for j2 in range(J):
            if j2 == j1:
                continue
            f2_fee = fees[c][j2]
            if f2_fee is None:
                continue
            s2 = max(jobs[j2]['earliest'], fin1 + xf_t[j1][j2])
            fin2 = s2 + jobs[j2]['duration']
            if fin2 > jobs[j2]['latest_finish']:
                continue
            rm2 = rig_mask(s2, fin2) if jobs[j2]['equipment'] else 0
            if rm1 & rm2:
                continue
            cost = f1_fee + f2_fee + xf_f[j1][j2] + it * tchg
            pairs.append((cost, j1, j2, (1 << j1) | (1 << j2), rm1 | rm2))
    pairs.sort()
    crew_pairs.append(pairs)
    print(f"Crew {c}: {len(pairs)} valid pairs, min cost={pairs[0][0] if pairs else 'NONE'}")

# Lower bound suffix min cost
min_rem = [0] * (C + 1)
for c in range(C - 1, -1, -1):
    min_rem[c] = min_rem[c + 1] + crew_pairs[c][0][0]

best_cost = float('inf')
best_assign = None
cur = [None] * C

# Also check if we order search by fewest pairs or crew order:
# Crew order 0..6 gives automatic lex tie-breaking when we try sorted pairs, wait:
# sorting pairs by (cost, j1, j2) means we still need to compare full assign vector on tie.
def dfs(c, jmask, rmask, cost):
    global best_cost, best_assign
    if cost + min_rem[c] > best_cost:
        return
    if c == C:
        cand_assign = tuple((x[0], x[1]) for x in cur)
        if cost < best_cost or (cost == best_cost and cand_assign < best_assign):
            best_cost = cost
            best_assign = cand_assign
        return
    for pcost, j1, j2, pjm, prm in crew_pairs[c]:
        if cost + pcost + min_rem[c + 1] > best_cost:
            break
        if (jmask & pjm) or (rmask & prm):
            continue
        cur[c] = (j1, j2)
        dfs(c + 1, jmask | pjm, rmask | prm, cost + pcost)

dfs(0, 0, 0, 0)
assert best_assign is not None, "No solution!"
parts = [f"{crews[c]['id']}:{jobs[j1]['id']}>{jobs[j2]['id']}" for c, (j1, j2) in enumerate(best_assign)]
ans = "|".join(parts) + f"|{best_cost}"
print("Canonical answer:", ans)

p5 = decrypt_page(5, ans)
print("\n--- PAGE 5 ---")
print(p5[:2000])
if len(p5) > 2000:
    print(f"... (total length {len(p5)})")
