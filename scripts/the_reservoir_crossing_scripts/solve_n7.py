import json, heapq
from nb_util import decrypt_page

with open('page_7.json') as f:
    p7 = json.load(f)
j = p7['evidence'][0]['json']
n = j['nodes']
edges = j['edges']
flow_target = j.get('demand', j.get('flow', j.get('units')))
print("JSON keys:", list(j.keys()), "n=", n, "edges=", len(edges), "target=", flow_target)
if flow_target is None:
    for k, v in j.items():
        if k not in ('nodes', 'edges'):
            print(k, v)
            flow_target = v

# Min-cost flow (successive shortest paths with potentials)
class MCMF:
    def __init__(self, n):
        self.n = n
        self.g = [[] for _ in range(n)]
        
    def add_edge(self, u, v, cap, cost, eid):
        self.g[u].append([v, cap, cost, len(self.g[v]), eid, cap]) # [to, cap, cost, rev, eid, orig_cap]
        self.g[v].append([u, 0, -cost, len(self.g[u]) - 1, None, 0])
        
    def min_cost_flow(self, s, t, maxf):
        n = self.n
        res = 0
        f = 0
        pot = [0] * n
        while f < maxf:
            dist = [10**30] * n
            dist[s] = 0
            pv = [-1] * n
            pe = [-1] * n
            pq = [(0, s)]
            while pq:
                d, u = heapq.heappop(pq)
                if d != dist[u]:
                    continue
                for idx, (v, cap, cost, rev, eid, orig) in enumerate(self.g[u]):
                    if cap > 0:
                        nd = d + cost + pot[u] - pot[v]
                        if nd < dist[v]:
                            dist[v] = nd
                            pv[v] = u
                            pe[v] = idx
                            heapq.heappush(pq, (nd, v))
            if dist[t] == 10**30:
                break
            for i in range(n):
                if dist[i] < 10**30:
                    pot[i] += dist[i]
            d = maxf - f
            v = t
            while v != s:
                u = pv[v]
                d = min(d, self.g[u][pe[v]][1])
                v = u
            f += d
            res += d * pot[t]
            v = t
            while v != s:
                u = pv[v]
                e = self.g[u][pe[v]]
                e[1] -= d
                self.g[v][e[3]][1] += d
                v = u
        assert f == maxf, f"Could only send {f}/{maxf}"
        return res

mcmf = MCMF(n)
for eid, u, v, cap, cost in edges:
    mcmf.add_edge(u, v, cap, cost, eid)

total_cost = mcmf.min_cost_flow(0, n - 1, flow_target)
used = []
for u in range(n):
    for v, cap, cost, rev, eid, orig in mcmf.g[u]:
        if eid is not None and orig - cap > 0:
            used.append((eid, orig - cap))
used.sort()
ans = f"{total_cost}|{','.join(f'{eid}:{amt}' for eid, amt in used)}"
print("Total cost:", total_cost)
print("Used pipes:", len(used))
print("Answer preview:", ans[:120] + "...")

p8 = decrypt_page(8, ans)
print("\n--- PAGE 8 ---")
print(p8[:2000])
if len(p8) > 2000:
    print(f"... (total length {len(p8)})")
