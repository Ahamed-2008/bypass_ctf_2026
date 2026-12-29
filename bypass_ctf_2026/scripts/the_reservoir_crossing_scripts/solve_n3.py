import json
from nb_util import decrypt_page

with open('page_3.json') as f:
    p3 = json.load(f)
j = p3['evidence'][0]['json']
N = j['size']
rows = j['rows']
cols = j['columns']
quads = j['quadrants'] # TL, TR, BL, BR
diag_m, diag_a = j['diagonals']

def propagate_line(line, clue):
    """
    line: list of N ints in {-1 (unknown), 0 (empty), 1 (filled)}
    clue: dict with 'runs' (list of int or None), 'total' (int)
    Returns (ok, new_line) where new_line has deduced 0/1s.
    """
    runs = clue['runs']
    total = clue['total']
    R = len(runs)
    # Identify null positions
    null_pos = [idx for idx, v in enumerate(runs) if v is None]
    known_sum = sum(v for v in runs if v is not None)
    
    # Generate all valid run tuples for this line (at most rem-1 = 8 tuples!)
    if not null_pos:
        candidates = [tuple(runs)]
    else:
        assert len(null_pos) == 2
        rem = total - known_sum
        candidates = []
        p0, p1 = null_pos
        for a in range(1, rem):
            b = rem - a
            r = list(runs)
            r[p0] = a
            r[p1] = b
            candidates.append(tuple(r))
            
    can0 = [False] * N
    can1 = [False] * N
    any_ok = False
    
    # Prefix checks for speed
    for rtuple in candidates:
        min_rem = [0] * (R + 1)
        for k in range(R - 1, -1, -1):
            min_rem[k] = rtuple[k] + (1 if k < R - 1 else 0) + min_rem[k + 1]
        if min_rem[0] > N:
            continue
            
        # Forward DP: reachable[pos] = bitmask of k (run index) reachable BEFORE placing run k at pos
        # A state (pos, k) means we have placed runs 0..k-1 inside 0..pos-1, and cell pos is free to be 0 or start run k.
        # Use Python big int bitmasks for fast transitions? Better: set/list of booleans.
        # R <= 10, N == 24 -> super tiny!
        # Let's track pref[pos][k] = can place 0..k-1 in 0..pos-1
        # Wait: when placing run k of length L at pos..pos+L-1, we need no 0 in pos..pos+L-1,
        # and if k < R-1, cell pos+L must not be 1, then transition to (pos+L+1, k+1).
        # If k == R-1, transition to (pos+L, R).
        
        # Prefix sums of 1s and 0s for O(1) validity check
        p1_sum = [0] * (N + 1)
        p0_sum = [0] * (N + 1)
        for i in range(N):
            p1_sum[i+1] = p1_sum[i] + (1 if line[i] == 1 else 0)
            p0_sum[i+1] = p0_sum[i] + (1 if line[i] == 0 else 0)
            
        # memo forward
        fwd = [[False] * (R + 1) for _ in range(N + 2)]
        fwd[0][0] = True
        for pos in range(N + 1):
            for k in range(R + 1):
                if not fwd[pos][k]:
                    continue
                if pos + min_rem[k] > N:
                    continue
                # Option 0: put 0 at pos (if pos < N and line[pos] != 1)
                if pos < N and line[pos] != 1:
                    fwd[pos + 1][k] = True
                # Option 1: put run k starting at pos
                if k < R:
                    L = rtuple[k]
                    end = pos + L
                    if end <= N and p0_sum[end] == p0_sum[pos]:
                        if k < R - 1:
                            if end < N and line[end] != 1:
                                fwd[end + 1][k + 1] = True
                        else:
                            fwd[end][k + 1] = True
        if not fwd[N][R]:
            continue
        any_ok = True
        
        # Backward DP: bwd[pos][k] = can place k..R-1 in pos..N-1
        bwd = [[False] * (R + 1) for _ in range(N + 2)]
        bwd[N][R] = True
        for pos in range(N, -1, -1):
            for k in range(R, -1, -1):
                if pos + min_rem[k] > N:
                    continue
                # Option 0
                if pos < N and line[pos] != 1 and bwd[pos + 1][k]:
                    bwd[pos][k] = True
                    can0[pos] = True
                # Option 1
                if k < R:
                    L = rtuple[k]
                    end = pos + L
                    if end <= N and p0_sum[end] == p0_sum[pos]:
                        ok_end = False
                        if k < R - 1:
                            if end < N and line[end] != 1 and bwd[end + 1][k + 1]:
                                ok_end = True
                        else:
                            if bwd[end][k + 1]:
                                ok_end = True
                        if ok_end:
                            bwd[pos][k] = True
                            if fwd[pos][k]:
                                for c in range(pos, end):
                                    can1[c] = True
                                if k < R - 1:
                                    can0[end] = True
        # Wait: in the loop above, can0[pos] was set even if not fwd[pos][k]! Let's fix that cleanly:
        for pos in range(N):
            for k in range(R + 1):
                if fwd[pos][k] and line[pos] != 1 and bwd[pos + 1][k]:
                    can0[pos] = True
                    break
        # Oops, we should reset can0 before computing from valid fwd&bwd, so let's not pollute can0 in the bwd build loop.

    # Re-do cleanly without pollution
    if not any_ok:
        return False, None
    return True, None

def propagate_line_clean(line, clue):
    runs = clue['runs']
    total = clue['total']
    R = len(runs)
    null_pos = [idx for idx, v in enumerate(runs) if v is None]
    known_sum = sum(v for v in runs if v is not None)
    
    if not null_pos:
        candidates = [tuple(runs)]
    else:
        rem = total - known_sum
        p0, p1 = null_pos
        candidates = []
        for a in range(1, rem):
            b = rem - a
            r = list(runs)
            r[p0] = a
            r[p1] = b
            candidates.append(tuple(r))
            
    p0_sum = [0] * (N + 1)
    for i in range(N):
        p0_sum[i+1] = p0_sum[i] + (1 if line[i] == 0 else 0)
        
    can0 = [False] * N
    can1 = [False] * N
    any_ok = False
    
    for rtuple in candidates:
        min_rem = [0] * (R + 1)
        for k in range(R - 1, -1, -1):
            min_rem[k] = rtuple[k] + (1 if k < R - 1 else 0) + min_rem[k + 1]
        if min_rem[0] > N:
            continue
            
        fwd = [[False] * (R + 1) for _ in range(N + 1)]
        fwd[0][0] = True
        for pos in range(N):
            for k in range(R + 1):
                if not fwd[pos][k] or pos + min_rem[k] > N:
                    continue
                if line[pos] != 1:
                    fwd[pos + 1][k] = True
                if k < R:
                    L = rtuple[k]
                    end = pos + L
                    if end <= N and p0_sum[end] == p0_sum[pos]:
                        if k < R - 1:
                            if end < N and line[end] != 1:
                                fwd[end + 1][k + 1] = True
                        else:
                            fwd[end][k + 1] = True
        if not fwd[N][R]:
            continue
        any_ok = True
        
        bwd = [[False] * (R + 1) for _ in range(N + 1)]
        bwd[N][R] = True
        for pos in range(N - 1, -1, -1):
            for k in range(R, -1, -1):
                if pos + min_rem[k] > N:
                    continue
                if line[pos] != 1 and bwd[pos + 1][k]:
                    bwd[pos][k] = True
                    if fwd[pos][k]:
                        can0[pos] = True
                if k < R:
                    L = rtuple[k]
                    end = pos + L
                    if end <= N and p0_sum[end] == p0_sum[pos]:
                        ok_end = (end < N and line[end] != 1 and bwd[end + 1][k + 1]) if k < R - 1 else bwd[end][k + 1]
                        if ok_end:
                            bwd[pos][k] = True
                            if fwd[pos][k]:
                                for c in range(pos, end):
                                    can1[c] = True
                                if k < R - 1:
                                    can0[end] = True
    if not any_ok:
        return False, None
    new_line = list(line)
    changed = False
    for i in range(N):
        if line[i] == -1:
            if can0[i] and not can1[i]:
                new_line[i] = 0
                changed = True
            elif can1[i] and not can0[i]:
                new_line[i] = 1
                changed = True
    return True, (new_line if changed else None)

def check_extra_constraints(grid):
    # Check quadrants and diagonals, and force cells if saturated!
    changed = False
    half = N // 2
    # Quadrants
    q_ranges = [
        (0, half, 0, half),
        (0, half, half, N),
        (half, N, 0, half),
        (half, N, half, N),
    ]
    for qi, (r0, r1, c0, c1) in enumerate(q_ranges):
        ones = 0
        unks = []
        for r in range(r0, r1):
            for c in range(c0, c1):
                v = grid[r][c]
                if v == 1: ones += 1
                elif v == -1: unks.append((r, c))
        target = quads[qi]
        if ones > target or ones + len(unks) < target:
            return False, False
        if unks:
            if ones == target:
                for r, c in unks: grid[r][c] = 0
                changed = True
            elif ones + len(unks) == target:
                for r, c in unks: grid[r][c] = 1
                changed = True
    # Diagonals
    for target, cells in [(diag_m, [(i, i) for i in range(N)]), (diag_a, [(i, N-1-i) for i in range(N)])]:
        ones = 0
        unks = []
        for r, c in cells:
            v = grid[r][c]
            if v == 1: ones += 1
            elif v == -1: unks.append((r, c))
        if ones > target or ones + len(unks) < target:
            return False, False
        if unks:
            if ones == target:
                for r, c in unks: grid[r][c] = 0
                changed = True
            elif ones + len(unks) == target:
                for r, c in unks: grid[r][c] = 1
                changed = True
    return True, changed

def propagate(grid):
    dirty_r = set(range(N))
    dirty_c = set(range(N))
    while dirty_r or dirty_c:
        while dirty_r:
            r = dirty_r.pop()
            ok, nl = propagate_line_clean(grid[r], rows[r])
            if not ok:
                return False
            if nl is not None:
                for c in range(N):
                    if grid[r][c] != nl[c]:
                        grid[r][c] = nl[c]
                        dirty_c.add(c)
        while dirty_c:
            c = dirty_c.pop()
            col_line = [grid[r][c] for r in range(N)]
            ok, nl = propagate_line_clean(col_line, cols[c])
            if not ok:
                return False
            if nl is not None:
                for r in range(N):
                    if grid[r][c] != nl[r]:
                        grid[r][c] = nl[r]
                        dirty_r.add(r)
        ok, chg = check_extra_constraints(grid)
        if not ok:
            return False
        if chg:
            dirty_r = set(range(N))
            dirty_c = set(range(N))
    return True

def solve(grid):
    if not propagate(grid):
        return None
    # Check if solved
    unks = [(r, c) for r in range(N) for c in range(N) if grid[r][c] == -1]
    if not unks:
        return grid
    # Pick unknown cell in most constrained row/col
    best_cell = None
    best_score = -1
    for r, c in unks:
        # Score by number of known cells in row + col
        kr = sum(1 for x in grid[r] if x != -1)
        kc = sum(1 for rr in range(N) if grid[rr][c] != -1)
        sc = kr + kc
        if sc > best_score:
            best_score = sc
            best_cell = (r, c)
    r, c = best_cell
    for val in (1, 0):
        g2 = [row[:] for row in grid]
        g2[r][c] = val
        res = solve(g2)
        if res is not None:
            return res
    return None

grid = [[-1] * N for _ in range(N)]
res = solve(grid)
assert res is not None, "No solution found!"
ans = ''.join(str(res[r][c]) for r in range(N) for c in range(N))
print("Solved! Length:", len(ans))
print("Answer preview:", ans[:64] + "...")

# Double-check all constraints
for r in range(N):
    assert sum(res[r]) == rows[r]['total']
for c in range(N):
    assert sum(res[r][c] for r in range(N)) == cols[c]['total']

p4 = decrypt_page(4, ans)
print("\n--- PAGE 4 ---")
print(p4[:2000])
if len(p4) > 2000:
    print(f"... (total length {len(p4)})")
