import json
import heapq
import hashlib
import hmac
import struct
import base64
import zlib

with open('/working_dir/c_8e446862be05a9b6/user_uploaded_files/ttl=63d/user_uploaded/The_Reservoir_Crossing.txt', 'r') as f:
    data = json.load(f)

def solve_fuel_route(task):
    n = task['nodes']
    edges = task['edges']
    portals = set(task['portals'])
    budget = task['budget']
    
    adj = [[] for _ in range(n)]
    for u, v, t, f in edges:
        adj[u].append((v, t, f))
        
    # State: (time, fuel, portal_used, node)
    # Priority queue ordered lexicographically by (time, fuel, portal_used)
    dist = {}
    pq = [(0, 0, 0, 0)]
    dist[(0, 0, 0)] = 0 # (node, fuel, portal_used) -> min time
    
    best = None
    
    while pq:
        t, f, p, u = heapq.heappop(pq)
        if best is not None and (t, f, p) >= best:
            continue
        if dist.get((u, f, p), float('inf')) < t:
            continue
        if u == n - 1:
            if best is None or (t, f, p) < best:
                best = (t, f, p)
            continue
            
        # Normal edges
        for v, dt, df in adj[u]:
            nf = f + df
            if nf <= budget:
                nt = t + dt
                if nt < dist.get((v, nf, p), float('inf')):
                    dist[(v, nf, p)] = nt
                    heapq.heappush(pq, (nt, nf, p, v))
                    
        # Portal jump
        if p == 0 and u in portals:
            for v in portals:
                if v != u:
                    nt = t + 4
                    if nt < dist.get((v, f, 1), float('inf')):
                        dist[(v, f, 1)] = nt
                        heapq.heappush(pq, (nt, f, 1, v))
                        
    return list(best)

def solve_dispatch_jobs(task):
    durations = task['durations']
    deadlines = task['deadlines']
    profits = task['profits']
    n = len(durations)
    
    # Sort jobs by deadline (EDD rule - Moore-Hodgson / DP for deadline scheduling)
    # Keep track of original indices for mask!
    jobs = sorted(range(n), key=lambda i: deadlines[i])
    
    # DP: state = finish_time -> (profit, -mask)  (we want max profit, min finish_time, min mask)
    # Actually we can just maximize (profit, -finish_time, -mask)
    dp = {0: (0, 0)} # time -> (profit, -mask)
    
    for idx in jobs:
        d = durations[idx]
        dl = deadlines[idx]
        p = profits[idx]
        bit = 1 << idx
        
        new_dp = dict(dp)
        for t, (prof, neg_mask) in dp.items():
            nt = t + d
            if nt <= dl:
                cand = (prof + p, -((-neg_mask) | bit))
                if nt not in new_dp or cand > new_dp[nt]:
                    new_dp[nt] = cand
        dp = new_dp
        
    best = None
    for t, (prof, neg_mask) in dp.items():
        mask = -neg_mask
        cand = (prof, -t, -mask)
        if best is None or cand > best:
            best = cand
            
    return [best[0], -best[1], -best[2]]

def solve_relief_assignment(task):
    costs = task['costs']
    groups = task['groups']
    quota = task['quota']
    n = len(costs)
    
    # n = 8! Small enough for bitmask DP: state (i, mask, q_used) -> (min_cost, assignment_tuple)
    # Wait: tie-breaking is lexicographically smallest assignment vector.
    # For a given (mask, q_used) after processing first i rows, we want the min cost, and if tied, lex smallest assignment tuple.
    # Using DP forward:
    dp = {(0, 0): (0, ())}
    for i in range(n):
        new_dp = {}
        gi = groups[i]
        for (mask, q), (c, assign) in dp.items():
            for j in range(n):
                if not (mask & (1 << j)):
                    nq = q + (1 if (gi == 0 and groups[j] == 0) else 0)
                    if nq > quota:
                        continue
                    nmask = mask | (1 << j)
                    nc = c + costs[i][j]
                    nassign = assign + (j,)
                    state = (nmask, nq)
                    cand = (nc, nassign)
                    if state not in new_dp or cand < new_dp[state]:
                        new_dp[state] = cand
        dp = new_dp
        
    best = None
    full_mask = (1 << n) - 1
    if (full_mask, quota) in dp:
        c, assign = dp[(full_mask, quota)]
        best = [c, list(assign)]
    return best

results = []
for task in data['register']:
    if task['type'] == 'Fuel route':
        results.append(solve_fuel_route(task))
    elif task['type'] == 'Dispatch jobs':
        results.append(solve_dispatch_jobs(task))
    elif task['type'] == 'Relief assignment':
        results.append(solve_relief_assignment(task))

print("Results:", results)
compact_json = json.dumps(results, separators=(',', ':'))
print("Compact JSON:", compact_json)
token = hashlib.sha256(compact_json.encode('ascii')).hexdigest()
print("Token:", token)

def decrypt_page(page_num, prev_answer, salt_hex, pages):
    page = pages[page_num - 1]
    assert page['number'] == page_num
    salt = bytes.fromhex(salt_hex)
    key = hashlib.sha256(prev_answer.encode('utf-8') + salt).digest()
    body = base64.b64decode(page['body'])
    
    keystream = bytearray()
    counter = 0
    while len(keystream) < len(body):
        msg = struct.pack('>HI', page_num, counter)
        keystream.extend(hmac.new(key, msg, hashlib.sha256).digest())
        counter += 1
        
    pt_compressed = bytes(b ^ k for b, k in zip(body, keystream))
    pt = zlib.decompress(pt_compressed)
    sha = hashlib.sha256(pt).hexdigest()
    assert sha == page['sha256'], f"SHA mismatch on page {page_num}: {sha} != {page['sha256']}"
    return pt.decode('utf-8')

p1 = decrypt_page(1, token, data['notebook']['salt'], data['notebook']['pages'])
print("\n--- PAGE 1 ---")
print(p1)
