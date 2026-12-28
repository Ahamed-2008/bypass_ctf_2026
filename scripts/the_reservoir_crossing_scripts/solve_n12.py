import json, subprocess
from nb_util import decrypt_page

with open('page_12.json') as f:
    p12 = json.load(f)
j = p12['evidence'][0]['json']
V = j['vertices']
L = j['left_size']
edges = j['edges']
quotas = j['quotas']

edge_lines = ','.join(f'{{{u},{v},{w}}}' for u, v, w in edges)
q_masks = []
q_cnts = []
for q in quotas:
    m = 0
    for v in q['vertices']:
        m |= (1 << v)
    q_masks.append(m)
    q_cnts.append(q['left_count'])

cpp = f"""
#include <iostream>
#include <vector>
#include <algorithm>
#include <climits>

using namespace std;

const int V = {V};
const int L = {L};
const int E = {len(edges)};
struct Edge {{ int u, v, w; }};
Edge edges[E] = {{{edge_lines}}};

const int Q = {len(quotas)};
int q_mask[Q] = {{{','.join(map(str, q_masks))}}};
int q_cnt[Q] = {{{','.join(map(str, q_cnts))}}};

int main() {{
    int best_cost = INT_MAX;
    vector<int> best_vec;
    
    // Iterate all combinations of L-1 vertices from 1..V-1
    // Use bitmask permutation: Gosper's hack for (V-1) choose (L-1)
    int limit = 1 << (V - 1);
    int mask = (1 << (L - 1)) - 1;
    while (mask < limit) {{
        int full = (mask << 1) | 1; // vertex 0 is fixed on the left
        bool ok = true;
        for (int q = 0; q < Q; q++) {{
            if (__builtin_popcount(full & q_mask[q]) != q_cnt[q]) {{
                ok = false;
                break;
            }}
        }}
        if (ok) {{
            int cost = 0;
            for (int i = 0; i < E; i++) {{
                int bu = (full >> edges[i].u) & 1;
                int bv = (full >> edges[i].v) & 1;
                if (bu != bv) cost += edges[i].w;
            }}
            if (cost <= best_cost) {{
                vector<int> vec;
                for (int v = 0; v < V; v++) if ((full >> v) & 1) vec.push_back(v);
                if (cost < best_cost || vec < best_vec) {{
                    best_cost = cost;
                    best_vec = vec;
                }}
            }}
        }}
        // Gosper's hack
        int c = mask & -mask;
        int r = mask + c;
        mask = (((r ^ mask) >> 2) / c) | r;
    }}
    cout << best_cost << "|";
    for (int i = 0; i < L; i++) {{
        if (i) cout << ",";
        cout << best_vec[i];
    }}
    cout << endl;
    return 0;
}}
"""

with open('solve_n12.cpp', 'w') as f:
    f.write(cpp)

subprocess.check_call(['g++', '-O3', 'solve_n12.cpp', '-o', 'solve_n12'])
ans = subprocess.check_output(['./solve_n12']).decode().strip()
print("Canonical answer:", ans)

# Verify
cost_s, vec_s = ans.split('|')
left = set(map(int, vec_s.split(',')))
assert 0 in left and len(left) == L
for q in quotas:
    assert sum(1 for v in q['vertices'] if v in left) == q['left_count']
tot = sum(w for u, v, w in edges if (u in left) != (v in left))
assert tot == int(cost_s)
print("Verified cut cost:", tot)

p13 = decrypt_page(13, ans)
print("\n--- PAGE 13 ---")
print(p13[:2000])
if len(p13) > 2000:
    print(f"... (total length {len(p13)})")
