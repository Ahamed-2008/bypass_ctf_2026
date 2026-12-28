"""Stage 1: solve the sudoku, then read one symbol per glyph row."""
import sys
from census_core import read

def solutions(g):
    """every completion of the grid (most constrained blank first)"""
    best = None
    for r in range(9):
        for c in range(9):
            if g[r][c]:
                continue
            used = set(g[r]) | {g[k][c] for k in range(9)}
            used |= {g[r//3*3 + a][c//3*3 + b] for a in range(3) for b in range(3)}
            free = [d for d in range(1, 10) if d not in used]
            if best is None or len(free) < len(best[2]):
                best = (r, c, free)
    if best is None:
        yield [row[:] for row in g]
        return
    r, c, free = best
    for d in free:
        g[r][c] = d
        yield from solutions(g)
    g[r][c] = 0

_, grid, glyphs, _ = read()
sols = list(solutions(grid))
assert len(sols) == 1, "the sudoku should have exactly one solution"
for row in sols[0]:
    print(" ".join(map(str, row)))
msg = "".join(symbols[sols[0][r][c] - 1] for r, c, symbols in glyphs)
print(msg)
if len(sys.argv) > 1:
    open(sys.argv[1], "w").write(msg)
