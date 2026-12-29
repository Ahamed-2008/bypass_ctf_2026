import json, heapq
from nb_util import decrypt_page

p1 = json.loads(decrypt_page(1, "118b96c7e5f9b1decd189f4e6955a19baffb89e48e04ab35275c3614cf02c3ab"))
net = p1['evidence'][0]['json']

nodes = net['nodes']
node_idx = {name: i for i, name in enumerate(nodes)}
n = len(nodes)
adj = [[] for _ in range(n)]
is_dag = True
for e in net['edges']:
    eid, u, v, toll, dur, eng, risk, col, per, ph, span = e
    ui, vi = node_idx[u], node_idx[v]
    if ui >= vi:
        is_dag = False
    adj[ui].append((eid, vi, toll, dur, eng, risk, col, per, ph, span))

print(f"n={n}, edges={len(net['edges'])}, is_dag={is_dag}")
cp1 = node_idx[net['checkpoints'][0]]
cp2 = node_idx[net['checkpoints'][1]]
E_max = net['energy']
R_max = net['risk']
T_max = net['deadline']
p_col = net['permit_color']
p_disc = net['permit_discount']
chg_fee = net['change_fee']

def next_dep(t, per, ph, span):
    if (t - ph) % per < span:
        return t
    # Smallest dt > 0 such that (t + dt - ph) % per == 0
    rem = (t - ph) % per
    return t + (per - rem)

# Since it's a DAG (nodes are ordered), we can do DP in topological order or Dijkstra!
# Wait: state = (node, cp_state, voucher_used, color_mask, last_color, time, energy, risk)
# That state space could be large if we track (time, energy, risk) explicitly without dominance!
# Since it's a DAG, we can just do Dijkstra on (cost, time, path_tuple, voucher_id) or prune dominated states!
# Actually, let's check how fast Dijkstra with dominance on (cost, time, energy, risk) per (node, cp_state, v_used, color_mask, last_color) is.
# Wait: even simpler, with topological DP or A*/Dijkstra:
# At a given (node, cp_state, v_used, color_mask, last_color), we want to keep Pareto-optimal (cost, time, energy, risk).
# Let's also precompute min possible remaining (cost, time, energy, risk) from each node to end for pruning!

min_rem_e = [float('inf')] * n
min_rem_r = [float('inf')] * n
min_rem_t = [float('inf')] * n
min_rem_e[n-1] = 0
min_rem_r[n-1] = 0
min_rem_t[n-1] = 0
for u in range(n-2, -1, -1):
    for eid, v, toll, dur, eng, risk, col, per, ph, span in adj[u]:
        if min_rem_e[v] + eng < min_rem_e[u]: min_rem_e[u] = min_rem_e[v] + eng
        if min_rem_r[v] + risk < min_rem_r[u]: min_rem_r[u] = min_rem_r[v] + risk
        if min_rem_t[v] + dur < min_rem_t[u]: min_rem_t[u] = min_rem_t[v] + dur

# Topological DP with simple Pareto pruning on (energy, risk, time, cost)
# State key: (cp_state, v_used, color_mask, last_color)
# Wait: last_color is in {0,1,2,3} or -1 at start.
# cp_state: 0 = before cp1, 1 = visited cp1 (not cp2), 2 = visited cp1 then cp2
# v_used: 0 or 1
# color_mask: 0..15

# Store for each node: dict key -> list of (cost, time, energy, risk, path, veid)
layers = [{} for _ in range(n)]
layers[0][(0, 0, 0, -1)] = [(0, 0, 0, 0, (0,), "")]

def add_state(d, key, cand):
    # cand = (cost, time, energy, risk, path, veid)
    # Remove any existing dominated by cand, or skip if cand is dominated
    c, t, e, r, p, ve = cand
    lst = d.get(key)
    if not lst:
        d[key] = [cand]
        return
    # Check if dominated by existing
    for ec, et, ee, er, ep, eve in lst:
        if ec <= c and et <= t and ee <= e and er <= r:
            if (ec, et, ee, er) < (c, t, e, r):
                return
            elif (p, ve) >= (ep, eve):
                return
    # Filter out those dominated by cand
    new_lst = [x for x in lst if not (c <= x[0] and t <= x[1] and e <= x[2] and r <= x[3] and (c, t, e, r, p, ve) < x)]
    new_lst.append(cand)
    d[key] = new_lst

# Also, wait: for a given edge, could waiting make a different departure time? No, "Take the earliest legal departure after arrival at a node"
# Since period/phase is monotonic in arrival time? Wait: earliest legal departure >= t1 is always <= earliest legal departure >= t2 if t1 <= t2!
# So smaller arrival time strictly dominates larger arrival time (no waiting anomaly).

for u in range(n - 1):
    if not layers[u]:
        continue
    # Prune dominance within each key by sorting? Already done in add_state.
    for key, lst in layers[u].items():
        cp_st, v_used, cmask, last_c = key
        for cost, t, eng, risk, path, veid in lst:
            for eid, v, toll, dur, de, dr, col, per, ph, span in adj[u]:
                ne = eng + de
                if ne + min_rem_e[v] > E_max:
                    continue
                nr = risk + dr
                if nr + min_rem_r[v] > R_max:
                    continue
                dep = next_dep(t, per, ph, span)
                nt = dep + dur
                if nt + min_rem_t[v] > T_max:
                    continue
                    
                ncp = cp_st
                if cp_st == 0 and v == cp1:
                    ncp = 1
                elif cp_st == 1 and v == cp2:
                    ncp = 2
                # Wait: what if we haven't visited cp1 and v == cp2? That doesn't count as visiting cp2 after cp1.
                # And since it's a DAG and cp1 < cp2, we must visit cp1 before cp2 anyway.
                
                ncmask = cmask | (1 << col)
                fee = 0 if last_c == -1 or last_c == col else chg_fee
                npath = path + (v,)
                
                # Option 1: don't use voucher on this edge
                nc = cost + toll + fee
                nkey = (ncp, v_used, ncmask, col)
                # Can't reach end with cp_st < 2 or v_used == 0 or cmask != 15
                if v == n - 1:
                    if ncp == 2 and v_used == 1 and ncmask == 15:
                        add_state(layers[v], nkey, (nc, nt, ne, nr, npath, veid))
                else:
                    add_state(layers[v], nkey, (nc, nt, ne, nr, npath, veid))
                    
                # Option 2: use voucher on this edge (only if cp_st >= 1 BEFORE taking this edge, v_used == 0, col == p_col)
                if cp_st >= 1 and v_used == 0 and col == p_col:
                    vtoll = max(0, toll - p_disc)
                    vnc = cost + vtoll + fee
                    vnkey = (ncp, 1, ncmask, col)
                    if v == n - 1:
                        if ncp == 2 and ncmask == 15:
                            add_state(layers[v], vnkey, (vnc, nt, ne, nr, npath, eid))
                    else:
                        add_state(layers[v], vnkey, (vnc, nt, ne, nr, npath, eid))
    # Free memory
    layers[u] = None

best = None
for key, lst in layers[n - 1].items():
    cp_st, v_used, cmask, last_c = key
    if cp_st == 2 and v_used == 1 and cmask == 15:
        for cost, t, eng, risk, path, veid in lst:
            cand = (cost, t, path, veid)
            if best is None or cand < best:
                best = cand

print("Best:", best)
cost, t, path, veid = best
ans = f"{'>'.join(nodes[i] for i in path)}|{veid}|{cost}|{t}"
print("Canonical answer:", ans)

p2 = decrypt_page(2, ans)
print("\n--- PAGE 2 ---")
print(p2[:2000])
if len(p2) > 2000:
    print(f"... (total length {len(p2)})")
