import json, subprocess
from nb_util import decrypt_page

with open('page_10.json') as f:
    p10 = json.load(f)
j = p10['evidence'][0]['json']
N = 11
dist = j['distance']
place = j['placement']
inter = j['interaction']

# Format C++ arrays
def fmt2d(mat, none_val=-1):
    rows = []
    for r in mat:
        rows.append('{' + ','.join(str(none_val if x is None else x) for x in r) + '}')
    return '{' + ','.join(rows) + '}'

cpp = f"""
#include <iostream>
#include <vector>
#include <algorithm>
#include <climits>
#include <tuple>

using namespace std;

const int N = {N};
int dist_m[N][N] = {fmt2d(dist)};
int place_m[N][N] = {fmt2d(place, -1)};
int inter_m[N][N] = {fmt2d(inter)};

int best_cost = INT_MAX;
int best_assign[N];
int cur_assign[N]; // cur_assign[inst] = site
int order[N];
int used_site = 0;

// Sort order by fewest valid sites
int min_place_rem[N + 1];

// Precompute sorted interaction weights of unassigned pairs? Even simpler:
// For each unassigned pair (i, j) with i < j, their minimum possible interaction cost is inter[i][j] * min_avail_dist.
// And for each unassigned i, min over available sites s of (place[i][s] + sum_assigned_k inter[i][k] * dist[s][assign[k]]).
// Also for an unassigned site s, compute min cost? Simple row-min + pair-min lower bound is super tight!

int rem_pair_w_sum[N + 1];

// Sorted list of distinct positive distances between all pairs of sites
int all_dists_min[N * N];

int compute_lb(int depth, int cur_cost) {{
    int lb = cur_cost;
    // Track available sites
    int avail_sites[N], na = 0;
    for (int s = 0; s < N; s++) if (!(used_site & (1 << s))) avail_sites[na++] = s;
    
    // For each unassigned inst, min placement + interaction with assigned
    int rem_w_cnt = 0;
    for (int di = depth; di < N; di++) {{
        int inst = order[di];
        int best_s = INT_MAX;
        for (int ai = 0; ai < na; ai++) {{
            int s = avail_sites[ai];
            int pc = place_m[inst][s];
            if (pc < 0) continue;
            for (int dj = 0; dj < depth; dj++) {{
                int oinst = order[dj];
                pc += inter_m[inst][oinst] * dist_m[s][cur_assign[oinst]];
            }}
            if (pc < best_s) best_s = pc;
        }}
        if (best_s == INT_MAX) return INT_MAX;
        lb += best_s;
        if (lb >= best_cost) return INT_MAX;
    }}
    
    // Interaction between unassigned pairs: inner product of descending weights and ascending distances
    int rem_n = N - depth;
    if (rem_n >= 2) {{
        int ws[60], nw = 0;
        for (int i = depth; i < N; i++) {{
            int ii = order[i];
            for (int j = i + 1; j < N; j++) {{
                int w = inter_m[ii][order[j]];
                if (w > 0) ws[nw++] = w;
            }}
        }}
        if (nw > 0) {{
            int ds[60], nd = 0;
            for (int i = 0; i < na; i++) {{
                int si = avail_sites[i];
                for (int j = i + 1; j < na; j++) {{
                    ds[nd++] = dist_m[si][avail_sites[j]];
                }}
            }}
            sort(ws, ws + nw, greater<int>());
            sort(ds, ds + nd);
            for (int k = 0; k < nw; k++) {{
                lb += ws[k] * ds[k];
            }}
        }}
    }}
    return lb;
}}

void dfs(int depth, int cur_cost) {{
    if (depth == N) {{
        if (cur_cost < best_cost) {{
            best_cost = cur_cost;
            for (int i = 0; i < N; i++) best_assign[i] = cur_assign[i];
        }}
        return;
    }}
    if (compute_lb(depth, cur_cost) >= best_cost) return;
    
    int inst = order[depth];
    // Collect valid candidates sorted by immediate incremental cost
    pair<int, int> cands[N];
    int nc = 0;
    for (int s = 0; s < N; s++) {{
        if (used_site & (1 << s)) continue;
        int pc = place_m[inst][s];
        if (pc < 0) continue;
        int inc = pc;
        for (int dj = 0; dj < depth; dj++) {{
            int oinst = order[dj];
            inc += inter_m[inst][oinst] * dist_m[s][cur_assign[oinst]];
        }}
        cands[nc++] = {{inc, s}};
    }}
    sort(cands, cands + nc);
    for (int i = 0; i < nc; i++) {{
        int inc = cands[i].first;
        int s = cands[i].second;
        if (cur_cost + inc >= best_cost) continue;
        cur_assign[inst] = s;
        used_site |= (1 << s);
        dfs(depth + 1, cur_cost + inc);
        used_site ^= (1 << s);
    }}
}}

int main() {{
    // Order by (fewest valid sites, -sum of interactions)
    vector<tuple<int, int, int>> ord;
    for (int i = 0; i < N; i++) {{
        int vc = 0, wsum = 0;
        for (int s = 0; s < N; s++) if (place_m[i][s] >= 0) vc++;
        for (int j = 0; j < N; j++) wsum += inter_m[i][j];
        ord.push_back({{vc, -wsum, i}});
    }}
    sort(ord.begin(), ord.end());
    for (int i = 0; i < N; i++) order[i] = get<2>(ord[i]);
    
    dfs(0, 0);
    cout << best_cost << "|";
    for (int i = 0; i < N; i++) {{
        if (i) cout << ",";
        cout << best_assign[i];
    }}
    cout << endl;
    return 0;
}}
"""

with open('solve_n10.cpp', 'w') as f:
    f.write(cpp)

subprocess.check_call(['g++', '-O3', 'solve_n10.cpp', '-o', 'solve_n10'])
out = subprocess.check_output(['./solve_n10']).decode().strip()
cost_s, assign_s = out.split('|')
ans = f"{assign_s}|{cost_s}"
print("Canonical answer:", ans)

# Verify cost in Python
assign = [int(x) for x in assign_s.split(',')]
assert len(set(assign)) == N
tot = 0
for i in range(N):
    assert place[i][assign[i]] is not None
    tot += place[i][assign[i]]
    for k in range(i + 1, N):
        tot += inter[i][k] * dist[assign[i]][assign[k]]
assert tot == int(cost_s), f"Mismatch {tot} != {cost_s}"
print("Verified total cost:", tot)

p11 = decrypt_page(11, ans)
print("\n--- PAGE 11 ---")
print(p11[:2000])
if len(p11) > 2000:
    print(f"... (total length {len(p11)})")
