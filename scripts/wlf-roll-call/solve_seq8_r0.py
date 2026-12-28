import sys, json
import wc_chain

recs = wc_chain.parse_seq(8)
d0 = json.loads(recs[0]["observations"])[0]["json"]
N = d0["size"]
row_specs = d0["rows"]
col_specs = d0["columns"]
quad_targets = d0["quadrants"] # TL, TR, BL, BR
diag_targets = d0["diagonals"] # main, anti

# For a line of length N with current cell states (-1 unk, 0 empty, 1 filled),
# runs (list of int or None), and total sum of runs:
# Each None must be >= 1, and sum of all runs == total.
# If 0 Nones: standard nonogram DP.
# If 2 Nones: sum of the 2 Nones = rem = total - sum(known).
# We can enumerate all valid (a, b) with a >= 1, b >= 1, a + b == rem, OR even faster,
# run a single DP tracking (pos, run_idx, rem_sum_left)!
# Since rem_sum_left <= 10 typically, enumerating (a, b) for 2 Nones is super fast and clean.

def expand_runs(spec):
    runs = spec["runs"]
    total = spec["total"]
    nones = [i for i, x in enumerate(runs) if x is None]
    if not nones:
        return [tuple(runs)]
    known_sum = sum(x for x in runs if x is not None)
    rem = total - known_sum
    if len(nones) == 1:
        r = list(runs); r[nones[0]] = rem
        return [tuple(r)]
    elif len(nones) == 2:
        i, j = nones
        out = []
        for a in range(1, rem):
            b = rem - a
            r = list(runs)
            r[i] = a; r[j] = b
            out.append(tuple(r))
        return out
    else:
        raise ValueError("Unexpected nones count")

row_run_opts = [expand_runs(s) for s in row_specs]
col_run_opts = [expand_runs(s) for s in col_specs]

def deduce_line(line, runs):
    """Given line (list of -1/0/1) and exact runs tuple, return (possible, can0_mask, can1_mask).
    Uses fast forward/backward DP."""
    n = len(line)
    k = len(runs)
    # Prefix min lengths
    # State: at position i (0..n), next run index j (0..k).
    # We compute can_reach[i][j] = True if prefix line[0:i] can be tiled by runs[0:j]
    # (ending in a gap or at end).
    fwd = [[False] * (k + 1) for _ in range(n + 1)]
    fwd[0][0] = True
    # prefix sum of bad-for-1 (i.e. line[x] == 0)
    has0 = [0] * (n + 1)
    for i in range(n):
        has0[i + 1] = has0[i] + (1 if line[i] == 0 else 0)

    for i in range(n):
        for j in range(k + 1):
            if not fwd[i][j]: continue
            # option 1: place 0 at i
            if line[i] != 1:
                fwd[i + 1][j] = True
            # option 2: place run j starting at i
            if j < k:
                L = runs[j]
                end = i + L
                if end <= n and (has0[end] - has0[i] == 0):
                    if j == k - 1:
                        fwd[end][k] = True
                    else:
                        if end < n and line[end] != 1:
                            fwd[end + 1][j + 1] = True
    if not fwd[n][k]:
        return False, 0, 0

    # Backward DP: bwd[i][j] = True if suffix line[i:n] can be tiled by runs[j:k]
    bwd = [[False] * (k + 1) for _ in range(n + 1)]
    bwd[n][k] = True
    for i in range(n - 1, -1, -1):
        for j in range(k, -1, -1):
            if line[i] != 1 and bwd[i + 1][j]:
                bwd[i][j] = True
            if j < k:
                L = runs[j]
                end = i + L
                if end <= n and (has0[end] - has0[i] == 0):
                    if j == k - 1:
                        if all(line[x] != 1 for x in range(end, n)):
                            bwd[i][j] = True
                    else:
                        if end < n and line[end] != 1 and bwd[end + 1][j + 1]:
                            bwd[i][j] = True

    can0 = 0
    can1 = 0
    # Mark which cells can be 0 or 1
    for i in range(n):
        if line[i] != 1:
            for j in range(k + 1):
                if fwd[i][j] and bwd[i + 1][j]:
                    can0 |= 1 << i
                    break
    for i in range(n):
        for j in range(k):
            if not fwd[i][j]: continue
            L = runs[j]
            end = i + L
            if end <= n and (has0[end] - has0[i] == 0):
                ok = False
                if j == k - 1:
                    ok = all(line[x] != 1 for x in range(end, n))
                else:
                    ok = (end < n and line[end] != 1 and bwd[end + 1][j + 1])
                if ok:
                    can1 |= ((1 << L) - 1) << i
                    if end < n:
                        can0 |= 1 << end
    # Also trailing 0s after last run
    # Already covered by the first loop (since fwd[i][k] and bwd[i+1][k] are True).
    return True, can0, can1

def deduce_multi(line, run_opts):
    """Intersect deductions across all surviving run options."""
    new_opts = []
    tot0 = 0
    tot1 = 0
    for r in run_opts:
        ok, c0, c1 = deduce_line(line, r)
        if ok:
            new_opts.append(r)
            tot0 |= c0
            tot1 |= c1
    if not new_opts:
        return False, new_opts, None
    # Cells forced to 0: not (tot1 & bit)
    # Cells forced to 1: not (tot0 & bit)
    updates = []
    for i in range(len(line)):
        if line[i] != -1: continue
        b = 1 << i
        if not (tot1 & b):
            if not (tot0 & b): return False, new_opts, None
            updates.append((i, 0))
        elif not (tot0 & b):
            updates.append((i, 1))
    return True, new_opts, updates

def count_group_prop(grid, cells, target):
    ones = 0
    unk = []
    for r, c in cells:
        v = grid[r][c]
        if v == 1: ones += 1
        elif v == -1: unk.append((r, c))
    if ones > target or ones + len(unk) < target:
        return False, []
    upd = []
    if ones == target and unk:
        upd = [(r, c, 0) for r, c in unk]
    elif ones + len(unk) == target and unk:
        upd = [(r, c, 1) for r, c in unk]
    return True, upd

half = N // 2
quads = [
    ([(r, c) for r in range(half) for c in range(half)], quad_targets[0]),
    ([(r, c) for r in range(half) for c in range(half, N)], quad_targets[1]),
    ([(r, c) for r in range(half, N) for c in range(half)], quad_targets[2]),
    ([(r, c) for r in range(half, N) for c in range(half, N)], quad_targets[3]),
]
diags = [
    ([(i, i) for i in range(N)], diag_targets[0]),
    ([(i, N - 1 - i) for i in range(N)], diag_targets[1]),
]

def propagate(grid, r_opts, c_opts):
    changed = True
    while changed:
        changed = False
        for r in range(N):
            line = grid[r]
            if -1 not in line and len(r_opts[r]) == 1:
                continue
            ok, nopts, upd = deduce_multi(line, r_opts[r])
            if not ok: return False, r_opts, c_opts
            if len(nopts) < len(r_opts[r]):
                r_opts[r] = nopts
            for c, v in upd:
                if grid[r][c] == -1:
                    grid[r][c] = v; changed = True
        for c in range(N):
            line = [grid[r][c] for r in range(N)]
            if -1 not in line and len(c_opts[c]) == 1:
                continue
            ok, nopts, upd = deduce_multi(line, c_opts[c])
            if not ok: return False, r_opts, c_opts
            if len(nopts) < len(c_opts[c]):
                c_opts[c] = nopts
            for r, v in upd:
                if grid[r][c] == -1:
                    grid[r][c] = v; changed = True
        for cells, tgt in quads + diags:
            ok, upd = count_group_prop(grid, cells, tgt)
            if not ok: return False, r_opts, c_opts
            for r, c, v in upd:
                if grid[r][c] == -1:
                    grid[r][c] = v; changed = True
    return True, r_opts, c_opts

grid = [[-1] * N for _ in range(N)]
ok, ro, co = propagate(grid, [list(x) for x in row_run_opts], [list(x) for x in col_run_opts])
unk_cnt = sum(1 for r in range(N) for c in range(N) if grid[r][c] == -1)
print(f"After initial prop: ok={ok}, unknown={unk_cnt}/{N*N}")

sols = []
nodes_visited = 0
def solve(grid, r_opts, c_opts):
    global nodes_visited
    nodes_visited += 1
    if len(sols) > 1: return
    grid = [list(row) for row in grid]
    r_opts = [list(x) for x in r_opts]
    c_opts = [list(x) for x in c_opts]
    ok, r_opts, c_opts = propagate(grid, r_opts, c_opts)
    if not ok: return
    unks = [(r, c) for r in range(N) for c in range(N) if grid[r][c] == -1]
    if not unks:
        sols.append("".join(str(grid[r][c]) for r in range(N) for c in range(N)))
        return
    # Pick cell in a row/col with smallest run_opts or most filled neighbors
    r, c = min(unks, key=lambda p: (len(r_opts[p[0]]) + len(c_opts[p[1]]), grid[p[0]].count(-1) + sum(1 for rr in range(N) if grid[rr][p[1]] == -1)))
    for v in (1, 0):
        g2 = [list(row) for row in grid]
        g2[r][c] = v
        solve(g2, r_opts, c_opts)

if ok:
    solve(grid, ro, co)
print(f"Solved! sols={len(sols)}, nodes={nodes_visited}")
if sols:
    with open("wc_seq8_r0.txt", "w") as f:
        f.write(sols[0])
    print("First 60 chars:", sols[0][:60])
