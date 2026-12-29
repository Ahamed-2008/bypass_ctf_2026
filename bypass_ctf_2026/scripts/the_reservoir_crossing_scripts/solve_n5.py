import json
from nb_util import decrypt_page

with open('page_5.json') as f:
    p5 = json.load(f)
j = p5['evidence'][0]['json']
N = j['size']
cages = j['cages']
givens = j['givens']

# Grid state
grid = [0] * (N * N)
row_used = [0] * N
col_used = [0] * N

cell_to_cage = [-1] * (N * N)
for ci, cage in enumerate(cages):
    for cell in cage['cells']:
        cell_to_cage[cell] = ci

# Apply givens and size-1 cages
def assign(cell, val):
    r, c = divmod(cell, N)
    bit = 1 << val
    if (row_used[r] & bit) or (col_used[c] & bit):
        return False
    grid[cell] = val
    row_used[r] |= bit
    col_used[c] |= bit
    return True

def unassign(cell):
    val = grid[cell]
    r, c = divmod(cell, N)
    bit = 1 << val
    grid[cell] = 0
    row_used[r] ^= bit
    col_used[c] ^= bit

for cell, val in givens:
    assert assign(cell, val)
for cage in cages:
    if len(cage['cells']) == 1:
        cell = cage['cells'][0]
        val = cage['sum']
        if grid[cell] == 0:
            assert assign(cell, val)
        else:
            assert grid[cell] == val

# Full cage constraint propagation + MRV backtracking
ALL_MASK = ((1 << (N + 1)) - 2) # bits 1..8

def get_domain(cell):
    r, c = divmod(cell, N)
    avail = ALL_MASK & ~(row_used[r] | col_used[c])
    if avail == 0:
        return 0
    ci = cell_to_cage[cell]
    if ci == -1:
        return avail
    cage = cages[ci]
    s = 0
    unk = 0
    for oc in cage['cells']:
        if grid[oc] != 0:
            s += grid[oc]
        elif oc != cell:
            unk += 1
    rem = cage['sum'] - s
    # Min/max sum of unk remaining other cells is unk*1 .. unk*8
    lo = max(1, rem - unk * N)
    hi = min(N, rem - unk * 1)
    if lo > hi:
        return 0
    c_mask = 0
    for v in range(lo, hi + 1):
        c_mask |= (1 << v)
    return avail & c_mask

def check_cage_ok(ci):
    cage = cages[ci]
    s = 0
    unk = 0
    for cell in cage['cells']:
        if grid[cell] != 0:
            s += grid[cell]
        else:
            unk += 1
    rem = cage['sum'] - s
    return unk * 1 <= rem <= unk * N

def propagate():
    # Simple singleton forcing loop
    assigned_stack = []
    while True:
        changed = False
        for cell in range(N * N):
            if grid[cell] != 0:
                continue
            dom = get_domain(cell)
            if dom == 0:
                for c in assigned_stack:
                    unassign(c)
                return None
            if (dom & (dom - 1)) == 0:
                val = dom.bit_length() - 1
                if not assign(cell, val):
                    for c in assigned_stack:
                        unassign(c)
                    return None
                assigned_stack.append(cell)
                changed = True
                ci = cell_to_cage[cell]
                if ci != -1 and not check_cage_ok(ci):
                    for c in assigned_stack:
                        unassign(c)
                    return None
        if not changed:
            break
    return assigned_stack

def solve():
    stack = propagate()
    if stack is None:
        return False
    # Find unassigned cell with smallest domain (MRV)
    best_cell = -1
    best_cnt = N + 1
    best_dom = 0
    for cell in range(N * N):
        if grid[cell] == 0:
            dom = get_domain(cell)
            if dom == 0:
                for c in stack: unassign(c)
                return False
            cnt = dom.bit_count()
            if cnt < best_cnt:
                best_cnt = cnt
                best_cell = cell
                best_dom = dom
    if best_cell == -1:
        return True
    dom = best_dom
    for v in range(1, N + 1):
        if dom & (1 << v):
            if assign(best_cell, v):
                ci = cell_to_cage[best_cell]
                if ci == -1 or check_cage_ok(ci):
                    if solve():
                        return True
                unassign(best_cell)
    for c in stack:
        unassign(c)
    return False

assert solve(), "No solution found!"
ans = ''.join(str(x) for x in grid)
print("Solved! Answer:", ans)

# Verify
for r in range(N):
    assert sorted(grid[r*N:(r+1)*N]) == list(range(1, N+1))
for c in range(N):
    assert sorted(grid[r*N+c] for r in range(N)) == list(range(1, N+1))
for cage in cages:
    assert sum(grid[cell] for cell in cage['cells']) == cage['sum']

p6 = decrypt_page(6, ans)
print("\n--- PAGE 6 ---")
print(p6[:2000])
if len(p6) > 2000:
    print(f"... (total length {len(p6)})")
