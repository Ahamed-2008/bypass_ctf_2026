import json, subprocess
from nb_util import decrypt_page

with open('page_20.json') as f:
    p20 = json.load(f)
j = p20['evidence'][0]['json']
M = j['machines']
jobs = j['jobs']
J = len(jobs)
ops_per_job = len(jobs[0])
total_ops = J * ops_per_job

# Format C++ arrays
m_arr = '{' + ','.join('{' + ','.join(str(op[0]) for op in jb) + '}' for jb in jobs) + '}'
d_arr = '{' + ','.join('{' + ','.join(str(op[1]) for op in jb) + '}' for jb in jobs) + '}'

cpp = f"""
#include <iostream>
#include <vector>
#include <algorithm>
#include <climits>

using namespace std;

const int J = {J};
const int O = {ops_per_job};
const int M = {M};
const int T = {total_ops};

int mach_of[J][O] = {m_arr};
int dur_of[J][O] = {d_arr};

int best_ms = INT_MAX;
int best_seq[T];
int cur_seq[T];

int cnt[J];
int j_ready[J];
int m_ready[M];

void dfs(int step) {{
    // Lower bound
    int lb = 0;
    int m_rem[M] = {{0}};
    for (int j = 0; j < J; j++) {{
        int jr = j_ready[j];
        for (int k = cnt[j]; k < O; k++) {{
            jr += dur_of[j][k];
            m_rem[mach_of[j][k]] += dur_of[j][k];
        }}
        if (jr > lb) lb = jr;
    }}
    for (int m = 0; m < M; m++) {{
        int mr = m_ready[m] + m_rem[m];
        if (mr > lb) lb = mr;
    }}
    if (lb > best_ms) return;
    
    if (step == T) {{
        int ms = 0;
        for (int j = 0; j < J; j++) if (j_ready[j] > ms) ms = j_ready[j];
        if (ms < best_ms) {{
            best_ms = ms;
            for (int i = 0; i < T; i++) best_seq[i] = cur_seq[i];
        }} else if (ms == best_ms) {{
            for (int i = 0; i < T; i++) {{
                if (cur_seq[i] < best_seq[i]) {{
                    for (int k = 0; k < T; k++) best_seq[k] = cur_seq[k];
                    break;
                }} else if (cur_seq[i] > best_seq[i]) {{
                    break;
                }}
            }}
        }}
        return;
    }}
    
    // Because we explore j=0..J-1 in order, if lb == best_ms we still explore for lex tie-break
    for (int j = 0; j < J; j++) {{
        if (cnt[j] >= O) continue;
        int k = cnt[j];
        int m = mach_of[j][k];
        int d = dur_of[j][k];
        int old_jr = j_ready[j];
        int old_mr = m_ready[m];
        int fin = max(old_jr, old_mr) + d;
        
        // Quick pruning: if fin > best_ms, skip
        if (fin > best_ms) continue;
        
        cnt[j]++;
        j_ready[j] = fin;
        m_ready[m] = fin;
        cur_seq[step] = j;
        dfs(step + 1);
        cnt[j]--;
        j_ready[j] = old_jr;
        m_ready[m] = old_mr;
    }}
}}

int main() {{
    // First run a quick greedy pass to seed best_ms? Or just DFS from 0
    // Greedy SPT/min-fin seed:
    int gcnt[J] = {{0}}, gjr[J] = {{0}}, gmr[M] = {{0}};
    for (int step = 0; step < T; step++) {{
        int bj = -1, bfin = INT_MAX;
        for (int j = 0; j < J; j++) {{
            if (gcnt[j] >= O) continue;
            int m = mach_of[j][gcnt[j]];
            int fin = max(gjr[j], gmr[m]) + dur_of[j][gcnt[j]];
            if (fin < bfin) {{ bfin = fin; bj = j; }}
        }}
        int m = mach_of[bj][gcnt[bj]];
        gjr[bj] = gmr[m] = bfin;
        gcnt[bj]++;
        best_seq[step] = bj;
    }}
    best_ms = 0;
    for (int j = 0; j < J; j++) if (gjr[j] > best_ms) best_ms = gjr[j];
    
    dfs(0);
    cout << best_ms << "|";
    for (int i = 0; i < T; i++) {{
        if (i) cout << ",";
        cout << best_seq[i];
    }}
    cout << endl;
    return 0;
}}
"""

with open('solve_n20.cpp', 'w') as f:
    f.write(cpp)

subprocess.check_call(['g++', '-O3', 'solve_n20.cpp', '-o', 'solve_n20'])
ans = subprocess.check_output(['./solve_n20']).decode().strip()
print("Canonical answer:", ans)

# Verify makespan
ms_s, seq_s = ans.split('|')
seq = list(map(int, seq_s.split(',')))
jr = [0] * J
mr = [0] * M
cnt = [0] * J
for jb in seq:
    m, d = jobs[jb][cnt[jb]]
    cnt[jb] += 1
    fin = max(jr[jb], mr[m]) + d
    jr[jb] = mr[m] = fin
assert all(c == ops_per_job for c in cnt)
assert max(jr) == int(ms_s)
print("Verified makespan:", max(jr))

p21 = decrypt_page(21, ans)
print("\n=== PAGE 21 (FLAG!) ===")
print(p21)
