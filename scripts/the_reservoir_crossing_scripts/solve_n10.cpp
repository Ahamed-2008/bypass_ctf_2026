
#include <iostream>
#include <vector>
#include <algorithm>
#include <climits>
#include <tuple>

using namespace std;

const int N = 11;
int dist_m[N][N] = {{0,31,36,44,66,15,39,34,26,36,66},{31,0,43,33,35,32,54,13,7,23,35},{36,43,0,10,50,21,11,56,48,20,34},{44,33,10,0,40,29,21,46,38,10,24},{66,35,50,40,0,51,61,48,42,30,16},{15,32,21,29,51,0,24,45,37,21,51},{39,54,11,21,61,24,0,67,59,31,45},{34,13,56,46,48,45,67,0,8,36,48},{26,7,48,38,42,37,59,8,0,28,42},{36,23,20,10,30,21,31,36,28,0,30},{66,35,34,24,16,51,45,48,42,30,0}};
int place_m[N][N] = {{-1,229,-1,248,272,744,207,353,-1,-1,188},{-1,-1,-1,-1,726,85,-1,343,670,382,137},{-1,640,-1,500,539,-1,569,-1,-1,452,405},{632,-1,753,280,723,373,169,694,739,-1,727},{730,320,281,421,-1,653,-1,166,343,742,159},{-1,426,140,758,714,411,270,309,-1,-1,314},{293,-1,229,628,265,-1,-1,-1,656,774,-1},{391,-1,-1,324,-1,-1,-1,261,567,289,701},{423,709,128,564,650,374,-1,281,721,-1,-1},{-1,-1,434,307,-1,283,440,526,773,-1,179},{249,323,453,-1,70,461,228,328,-1,-1,462}};
int inter_m[N][N] = {{0,6,4,0,0,5,5,5,5,4,1},{6,0,2,6,3,1,5,4,0,0,1},{4,2,0,5,3,3,4,3,6,1,6},{0,6,5,0,0,3,2,3,6,0,6},{0,3,3,0,0,5,1,4,0,4,4},{5,1,3,3,5,0,0,0,6,0,2},{5,5,4,2,1,0,0,0,4,5,4},{5,4,3,3,4,0,0,0,0,2,5},{5,0,6,6,0,6,4,0,0,2,4},{4,0,1,0,4,0,5,2,2,0,1},{1,1,6,6,4,2,4,5,4,1,0}};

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

int compute_lb(int depth, int cur_cost) {
    int lb = cur_cost;
    // Track available sites
    int avail_sites[N], na = 0;
    for (int s = 0; s < N; s++) if (!(used_site & (1 << s))) avail_sites[na++] = s;
    
    // For each unassigned inst, min placement + interaction with assigned
    int rem_w_cnt = 0;
    for (int di = depth; di < N; di++) {
        int inst = order[di];
        int best_s = INT_MAX;
        for (int ai = 0; ai < na; ai++) {
            int s = avail_sites[ai];
            int pc = place_m[inst][s];
            if (pc < 0) continue;
            for (int dj = 0; dj < depth; dj++) {
                int oinst = order[dj];
                pc += inter_m[inst][oinst] * dist_m[s][cur_assign[oinst]];
            }
            if (pc < best_s) best_s = pc;
        }
        if (best_s == INT_MAX) return INT_MAX;
        lb += best_s;
        if (lb >= best_cost) return INT_MAX;
    }
    
    // Interaction between unassigned pairs: inner product of descending weights and ascending distances
    int rem_n = N - depth;
    if (rem_n >= 2) {
        int ws[60], nw = 0;
        for (int i = depth; i < N; i++) {
            int ii = order[i];
            for (int j = i + 1; j < N; j++) {
                int w = inter_m[ii][order[j]];
                if (w > 0) ws[nw++] = w;
            }
        }
        if (nw > 0) {
            int ds[60], nd = 0;
            for (int i = 0; i < na; i++) {
                int si = avail_sites[i];
                for (int j = i + 1; j < na; j++) {
                    ds[nd++] = dist_m[si][avail_sites[j]];
                }
            }
            sort(ws, ws + nw, greater<int>());
            sort(ds, ds + nd);
            for (int k = 0; k < nw; k++) {
                lb += ws[k] * ds[k];
            }
        }
    }
    return lb;
}

void dfs(int depth, int cur_cost) {
    if (depth == N) {
        if (cur_cost < best_cost) {
            best_cost = cur_cost;
            for (int i = 0; i < N; i++) best_assign[i] = cur_assign[i];
        }
        return;
    }
    if (compute_lb(depth, cur_cost) >= best_cost) return;
    
    int inst = order[depth];
    // Collect valid candidates sorted by immediate incremental cost
    pair<int, int> cands[N];
    int nc = 0;
    for (int s = 0; s < N; s++) {
        if (used_site & (1 << s)) continue;
        int pc = place_m[inst][s];
        if (pc < 0) continue;
        int inc = pc;
        for (int dj = 0; dj < depth; dj++) {
            int oinst = order[dj];
            inc += inter_m[inst][oinst] * dist_m[s][cur_assign[oinst]];
        }
        cands[nc++] = {inc, s};
    }
    sort(cands, cands + nc);
    for (int i = 0; i < nc; i++) {
        int inc = cands[i].first;
        int s = cands[i].second;
        if (cur_cost + inc >= best_cost) continue;
        cur_assign[inst] = s;
        used_site |= (1 << s);
        dfs(depth + 1, cur_cost + inc);
        used_site ^= (1 << s);
    }
}

int main() {
    // Order by (fewest valid sites, -sum of interactions)
    vector<tuple<int, int, int>> ord;
    for (int i = 0; i < N; i++) {
        int vc = 0, wsum = 0;
        for (int s = 0; s < N; s++) if (place_m[i][s] >= 0) vc++;
        for (int j = 0; j < N; j++) wsum += inter_m[i][j];
        ord.push_back({vc, -wsum, i});
    }
    sort(ord.begin(), ord.end());
    for (int i = 0; i < N; i++) order[i] = get<2>(ord[i]);
    
    dfs(0, 0);
    cout << best_cost << "|";
    for (int i = 0; i < N; i++) {
        if (i) cout << ",";
        cout << best_assign[i];
    }
    cout << endl;
    return 0;
}
