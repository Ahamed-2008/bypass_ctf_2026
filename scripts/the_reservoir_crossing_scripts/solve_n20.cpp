
#include <iostream>
#include <vector>
#include <algorithm>
#include <climits>

using namespace std;

const int J = 5;
const int O = 3;
const int M = 3;
const int T = 15;

int mach_of[J][O] = {{2,1,0},{1,2,0},{2,0,1},{1,2,0},{2,0,1}};
int dur_of[J][O] = {{6,6,4},{5,8,2},{6,3,2},{2,2,4},{8,4,3}};

int best_ms = INT_MAX;
int best_seq[T];
int cur_seq[T];

int cnt[J];
int j_ready[J];
int m_ready[M];

void dfs(int step) {
    // Lower bound
    int lb = 0;
    int m_rem[M] = {0};
    for (int j = 0; j < J; j++) {
        int jr = j_ready[j];
        for (int k = cnt[j]; k < O; k++) {
            jr += dur_of[j][k];
            m_rem[mach_of[j][k]] += dur_of[j][k];
        }
        if (jr > lb) lb = jr;
    }
    for (int m = 0; m < M; m++) {
        int mr = m_ready[m] + m_rem[m];
        if (mr > lb) lb = mr;
    }
    if (lb > best_ms) return;
    
    if (step == T) {
        int ms = 0;
        for (int j = 0; j < J; j++) if (j_ready[j] > ms) ms = j_ready[j];
        if (ms < best_ms) {
            best_ms = ms;
            for (int i = 0; i < T; i++) best_seq[i] = cur_seq[i];
        } else if (ms == best_ms) {
            for (int i = 0; i < T; i++) {
                if (cur_seq[i] < best_seq[i]) {
                    for (int k = 0; k < T; k++) best_seq[k] = cur_seq[k];
                    break;
                } else if (cur_seq[i] > best_seq[i]) {
                    break;
                }
            }
        }
        return;
    }
    
    // Because we explore j=0..J-1 in order, if lb == best_ms we still explore for lex tie-break
    for (int j = 0; j < J; j++) {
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
    }
}

int main() {
    // First run a quick greedy pass to seed best_ms? Or just DFS from 0
    // Greedy SPT/min-fin seed:
    int gcnt[J] = {0}, gjr[J] = {0}, gmr[M] = {0};
    for (int step = 0; step < T; step++) {
        int bj = -1, bfin = INT_MAX;
        for (int j = 0; j < J; j++) {
            if (gcnt[j] >= O) continue;
            int m = mach_of[j][gcnt[j]];
            int fin = max(gjr[j], gmr[m]) + dur_of[j][gcnt[j]];
            if (fin < bfin) { bfin = fin; bj = j; }
        }
        int m = mach_of[bj][gcnt[bj]];
        gjr[bj] = gmr[m] = bfin;
        gcnt[bj]++;
        best_seq[step] = bj;
    }
    best_ms = 0;
    for (int j = 0; j < J; j++) if (gjr[j] > best_ms) best_ms = gjr[j];
    
    dfs(0);
    cout << best_ms << "|";
    for (int i = 0; i < T; i++) {
        if (i) cout << ",";
        cout << best_seq[i];
    }
    cout << endl;
    return 0;
}
