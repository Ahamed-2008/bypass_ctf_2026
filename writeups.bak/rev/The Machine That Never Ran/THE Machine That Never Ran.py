import subprocess
import sys

PARTS = ["XLBBXX", "XBLLBX", "XLXXF.", "FXBBFL", "XFFX.B"]
START = ["000231", "223222", "12032.", "223123", "3033.0"]
ARMS = {"B": (0, 1), "L": (0, 2), "F": (3, 0, 1), "X": (0, 1, 2, 3)}
STEP = [(-1, 0), (0, 1), (1, 0), (0, -1)]
ROWS, COLS, TURNS = 5, 6, 7

pos = [[0 if ch == "." else int(ch) for ch in row] for row in START]


def strike(r, c, face, hits, source=None):
    if not (0 <= r < ROWS and 0 <= c < COLS) or PARTS[r][c] == ".":
        return
    arms = {(pos[r][c] + a) % 4 for a in ARMS[PARTS[r][c]]}
    if face not in arms or hits[r][c] >= 2:
        return

    jammed = hits[r][c] == 1 or any(
        hits.get_at(r + dr, c + dc) > 0
        for dr, dc in STEP
        if (r + dr, c + dc) != source
    )
    hits[r][c] += 1
    pos[r][c] = (pos[r][c] + (3 if jammed else 1)) % 4

    for out in ((face + 1) % 4, (face + 2) % 4, (face + 3) % 4):
        if out in arms:
            dr, dc = STEP[out]
            strike(r + dr, c + dc, (out + 2) % 4, hits, (r, c))


class Hits(list):
    def __init__(self):
        super().__init__([0] * COLS for _ in range(ROWS))

    def get_at(self, r, c):
        return self[r][c] if 0 <= r < ROWS and 0 <= c < COLS else 0


def render():
    return "\n".join(
        "".join("." if PARTS[r][c] == "." else str(pos[r][c]) for c in range(COLS))
        for r in range(ROWS)
    )


for turn in range(1, TURNS + 1):
    strike(2, 0, 3, Hits())
    print(f"turn {turn}\n{render()}\n")

if len(sys.argv) > 1:
    out = subprocess.run([sys.argv[1]], input=render() + "\n", capture_output=True, text=True)
    print(out.stdout.strip().splitlines()[-1])
