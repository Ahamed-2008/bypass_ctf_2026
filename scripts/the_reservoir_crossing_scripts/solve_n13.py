import json
from nb_util import decrypt_page

with open('page_13.json') as f:
    p13 = json.load(f)
j = p13['evidence'][0]['json']
N = j['vertices']
w = j['diagonal_cost']

# Verify symmetry
for a in range(N):
    for b in range(N):
        assert w[a][b] == w[b][a]

# Interval DP: dp[i][j] = min cost of internal diagonals strictly inside polygon (i..j)
INF = 10**18
dp = [[0] * N for _ in range(N)]
choice = [[-1] * N for _ in range(N)]
# For exact tie-breaking we can store the sorted tuple of diagonals only when there are ties,
# or check if there are any ties at all!
ties = 0
for length in range(2, N):
    for i in range(N - length):
        j_idx = i + length
        best = INF
        bk = -1
        for k in range(i + 1, j_idx):
            c = dp[i][k] + dp[k][j_idx]
            if k - i >= 2:
                c += w[i][k]
            if j_idx - k >= 2:
                c += w[k][j_idx]
            if c < best:
                best = c
                bk = k
            elif c == best:
                ties += 1
        dp[i][j_idx] = best
        choice[i][j_idx] = bk

print(f"N={N}, min cost={dp[0][N-1]}, tie events={ties}")

diags = []
def recon(i, j_idx):
    if j_idx - i < 2:
        return
    k = choice[i][j_idx]
    if k - i >= 2:
        diags.append((i, k))
        recon(i, k)
    if j_idx - k >= 2:
        diags.append((k, j_idx))
        recon(k, j_idx)

recon(0, N - 1)
diags.sort()
assert len(diags) == N - 3
assert sum(w[a][b] for a, b in diags) == dp[0][N - 1]
ans = f"{dp[0][N-1]}|{','.join(f'{a}-{b}' for a, b in diags)}"
print("Answer preview:", ans[:120] + "...")

p14 = decrypt_page(14, ans)
print("\n--- PAGE 14 ---")
print(p14[:2000])
if len(p14) > 2000:
    print(f"... (total length {len(p14)})")
