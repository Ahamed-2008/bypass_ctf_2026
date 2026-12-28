import json, subprocess
from nb_util import decrypt_page

with open('page_15.json') as f:
    p15 = json.load(f)
j = p15['evidence'][0]['json']
items = j['items']
b0, b1, b2 = j['budgets']
N = len(items)

# Format items for C++
# Sort by descending ratio v / (c0/b0 + c1/b1 + c2/b2)
item_lines = ','.join(
    f'{{{i},{it["costs"][0]},{it["costs"][1]},{it["costs"][2]},{it["value"]}}}'
    for i, it in enumerate(items)
)

cpp = f"""
#include <iostream>
#include <vector>
#include <algorithm>

using namespace std;

const int N = {N};
const int B0 = {b0}, B1 = {b1}, B2 = {b2};

struct Item {{ int id, c0, c1, c2, v; }};
Item orig[N] = {{{item_lines}}};
Item items[N];

int best_v = -1;
int best_mask = 0;

// Upper bound using single-dimension fractional knapsack along each of the 3 dimensions!
double ub_dim(int idx, int r0, int r1, int r2) {{
    // Quick total remaining value bound first:
    // Better: pre-sorted orderings for each dimension!
    return 1e18;
}}

int ord0[N], ord1[N], ord2[N];

inline double frac_ub(int start_mask, int r0, int r1, int r2) {{
    double ub0 = 0, ub1 = 0, ub2 = 0;
    int rem = r0;
    for (int i = 0; i < N; i++) {{
        int k = ord0[i];
        if ((start_mask >> k) & 1) continue;
        if (items[k].c0 <= rem) {{
            rem -= items[k].c0;
            ub0 += items[k].v;
        }} else {{
            ub0 += items[k].v * ((double)rem / items[k].c0);
            break;
        }}
    }}
    rem = r1;
    for (int i = 0; i < N; i++) {{
        int k = ord1[i];
        if ((start_mask >> k) & 1) continue;
        if (items[k].c1 <= rem) {{
            rem -= items[k].c1;
            ub1 += items[k].v;
        }} else {{
            ub1 += items[k].v * ((double)rem / items[k].c1);
            break;
        }}
    }}
    rem = r2;
    for (int i = 0; i < N; i++) {{
        int k = ord2[i];
        if ((start_mask >> k) & 1) continue;
        if (items[k].c2 <= rem) {{
            rem -= items[k].c2;
            ub2 += items[k].v;
        }} else {{
            ub2 += items[k].v * ((double)rem / items[k].c2);
            break;
        }}
    }}
    return min({{ub0, ub1, ub2}});
}}

int suf_v[N + 1];

// Better: for each depth, decided mask is all bits < idx!
void dfs(int idx, int r0, int r1, int r2, int val, int sel_orig_mask) {{
    if (idx == N) {{
        if (val > best_v) {{
            best_v = val;
            best_mask = sel_orig_mask;
        }} else if (val == best_v) {{
            // Lexicographically smallest sorted ID list comparison
            vector<int> a, b;
            for (int i = 0; i < N; i++) {{
                if ((sel_orig_mask >> i) & 1) a.push_back(i);
                if ((best_mask >> i) & 1) b.push_back(i);
            }}
            if (a < b) best_mask = sel_orig_mask;
        }}
        return;
    }}
    if (val + suf_v[idx] < best_v) return;
    
    int decided = (1 << idx) - 1;
    // Fractional UB on items >= idx
    double ub = frac_ub(decided, r0, r1, r2);
    if (val + (int)(ub + 1e-9) < best_v) return;
    
    // Branch: take idx
    const Item& it = items[idx];
    if (it.c0 <= r0 && it.c1 <= r1 && it.c2 <= r2) {{
        dfs(idx + 1, r0 - it.c0, r1 - it.c1, r2 - it.c2, val + it.v, sel_orig_mask | (1 << it.id));
    }}
    // Branch: skip idx
    dfs(idx + 1, r0, r1, r2, val, sel_orig_mask);
}}

int main() {{
    for (int i = 0; i < N; i++) items[i] = orig[i];
    sort(items, items + N, [](const Item& a, const Item& b) {{
        double ra = a.v / ((double)a.c0/B0 + (double)a.c1/B1 + (double)a.c2/B2);
        double rb = b.v / ((double)b.c0/B0 + (double)b.c1/B1 + (double)b.c2/B2);
        return ra > rb;
    }});
    for (int i = 0; i < N; i++) ord0[i] = ord1[i] = ord2[i] = i;
    sort(ord0, ord0 + N, [](int a, int b) {{ return (double)items[a].v / items[a].c0 > (double)items[b].v / items[b].c0; }});
    sort(ord1, ord1 + N, [](int a, int b) {{ return (double)items[a].v / items[a].c1 > (double)items[b].v / items[b].c1; }});
    sort(ord2, ord2 + N, [](int a, int b) {{ return (double)items[a].v / items[a].c2 > (double)items[b].v / items[b].c2; }});
    suf_v[N] = 0;
    for (int i = N - 1; i >= 0; i--) suf_v[i] = suf_v[i + 1] + items[i].v;
    
    dfs(0, B0, B1, B2, 0, 0);
    cout << best_v << "|";
    bool first = true;
    for (int i = 0; i < N; i++) {{
        if ((best_mask >> i) & 1) {{
            if (!first) cout << ",";
            first = false;
            cout << i;
        }}
    }}
    cout << endl;
    return 0;
}}
"""

with open('solve_n15.cpp', 'w') as f:
    f.write(cpp)

subprocess.check_call(['g++', '-O3', 'solve_n15.cpp', '-o', 'solve_n15'])
out = subprocess.check_output(['./solve_n15']).decode().strip()
val_s, ids_s = out.split('|')
sel_ids = [items[int(i)]['id'] for i in ids_s.split(',')]
sel_ids.sort()
ans = f"{val_s}|{','.join(sel_ids)}"
print("Canonical answer:", ans)

# Verify
s0 = sum(items[int(i)]['costs'][0] for i in ids_s.split(','))
s1 = sum(items[int(i)]['costs'][1] for i in ids_s.split(','))
s2 = sum(items[int(i)]['costs'][2] for i in ids_s.split(','))
sv = sum(items[int(i)]['value'] for i in ids_s.split(','))
assert s0 <= b0 and s1 <= b1 and s2 <= b2 and sv == int(val_s)
print(f"Verified sums: {s0}/{b0}, {s1}/{b1}, {s2}/{b2}, val={sv}")

p16 = decrypt_page(16, ans)
print("\n--- PAGE 16 ---")
print(p16[:2000])
if len(p16) > 2000:
    print(f"... (total length {len(p16)})")
