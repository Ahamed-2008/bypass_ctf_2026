
#include <iostream>
#include <vector>
#include <algorithm>
#include <climits>

using namespace std;

const int V = 22;
const int L = 11;
const int E = 101;
struct Edge { int u, v, w; };
Edge edges[E] = {{0,5,47},{0,6,61},{0,8,36},{0,11,18},{0,15,65},{0,17,77},{0,19,29},{0,20,50},{0,21,65},{1,6,45},{1,8,34},{1,9,72},{1,16,61},{1,17,40},{1,20,72},{2,3,17},{2,4,37},{2,7,23},{2,9,74},{2,10,68},{2,15,45},{2,18,6},{2,19,52},{3,4,9},{3,5,46},{3,8,16},{3,10,16},{3,11,59},{3,12,2},{3,15,22},{3,17,73},{3,19,4},{3,21,61},{4,8,25},{4,10,10},{4,11,48},{4,14,77},{4,17,66},{4,18,32},{5,10,40},{5,11,46},{5,14,38},{5,19,39},{5,20,24},{6,7,1},{6,8,34},{6,15,46},{6,18,35},{6,19,55},{6,20,43},{7,9,35},{7,10,60},{7,12,8},{7,13,29},{7,18,55},{7,20,33},{7,21,14},{8,10,17},{8,12,2},{8,13,43},{8,14,21},{8,16,14},{8,20,72},{9,10,50},{9,11,24},{9,12,55},{9,14,76},{9,15,8},{9,18,75},{9,21,62},{10,11,3},{10,17,55},{10,18,76},{10,19,29},{10,21,31},{11,15,41},{11,16,33},{11,17,13},{11,18,78},{11,20,9},{11,21,6},{12,13,10},{12,15,57},{12,16,4},{12,17,73},{12,18,18},{12,19,36},{12,20,63},{13,14,13},{13,15,55},{13,18,28},{14,15,37},{14,17,9},{14,20,60},{14,21,25},{15,16,44},{15,20,61},{17,20,22},{18,21,61},{19,20,44},{19,21,22}};

const int Q = 5;
int q_mask[Q] = {970780,3793040,1499776,28864,3220805};
int q_cnt[Q] = {3,4,3,1,3};

int main() {
    int best_cost = INT_MAX;
    vector<int> best_vec;
    
    // Iterate all combinations of L-1 vertices from 1..V-1
    // Use bitmask permutation: Gosper's hack for (V-1) choose (L-1)
    int limit = 1 << (V - 1);
    int mask = (1 << (L - 1)) - 1;
    while (mask < limit) {
        int full = (mask << 1) | 1; // vertex 0 is fixed on the left
        bool ok = true;
        for (int q = 0; q < Q; q++) {
            if (__builtin_popcount(full & q_mask[q]) != q_cnt[q]) {
                ok = false;
                break;
            }
        }
        if (ok) {
            int cost = 0;
            for (int i = 0; i < E; i++) {
                int bu = (full >> edges[i].u) & 1;
                int bv = (full >> edges[i].v) & 1;
                if (bu != bv) cost += edges[i].w;
            }
            if (cost <= best_cost) {
                vector<int> vec;
                for (int v = 0; v < V; v++) if ((full >> v) & 1) vec.push_back(v);
                if (cost < best_cost || vec < best_vec) {
                    best_cost = cost;
                    best_vec = vec;
                }
            }
        }
        // Gosper's hack
        int c = mask & -mask;
        int r = mask + c;
        mask = (((r ^ mask) >> 2) / c) | r;
    }
    cout << best_cost << "|";
    for (int i = 0; i < L; i++) {
        if (i) cout << ",";
        cout << best_vec[i];
    }
    cout << endl;
    return 0;
}
