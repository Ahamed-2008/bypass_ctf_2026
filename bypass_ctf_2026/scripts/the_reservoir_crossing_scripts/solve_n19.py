import json
from fractions import Fraction
from nb_util import decrypt_page

with open('page_19.json') as f:
    p19 = json.load(f)
j = p19['evidence'][0]['json']
print("Keys:", list(j.keys()))
for k in j:
    if k != 'frames':
        print(f"  {k}: {j[k]}")

frames = sorted(j['frames'], key=lambda f: f['tick'])
frame_sets = [(fr['tick'], set(tuple(p) for p in fr['points'])) for fr in frames]
print(f"num frames={len(frames)}, ticks={[t for t, _ in frame_sets]}")

x0, y0 = j['anchored_position'] if 'anchored_position' in j else j.get('start_position', j.get('initial_position'))
vx_lo, vx_hi = j.get('velocity_bounds', j.get('v_bounds'))
ax_lo, ax_hi = j.get('acceleration_bounds', j.get('a_bounds'))

def solve_1d(p0, t1, p1, t2, p2):
    # v*t1 + a*t1*(t1-1)/2 = p1 - p0
    # v*t2 + a*t2*(t2-1)/2 = p2 - p0
    # Notice: (p1 - p0)/t1 = v + a*(t1-1)/2
    #         (p2 - p0)/t2 = v + a*(t2-1)/2
    # Subtract: a*(t2 - t1)/2 = (p2 - p0)/t2 - (p1 - p0)/t1
    rhs1 = Fraction(p1 - p0, t1)
    rhs2 = Fraction(p2 - p0, t2)
    a = (rhs2 - rhs1) * 2 / (t2 - t1)
    if a.denominator != 1:
        return None
    v = rhs1 - a * (t1 - 1) / 2
    if v.denominator != 1:
        return None
    return int(v), int(a)

t1, pts1 = frame_sets[1]
t2, pts2 = frame_sets[2]

sols = []
seen = set()
for x1, y1 in pts1:
    for x2, y2 in pts2:
        rx = solve_1d(x0, t1, x1, t2, x2)
        if rx is None:
            continue
        vx, ax = rx
        if not (vx_lo <= vx <= vx_hi and ax_lo <= ax <= ax_hi):
            continue
        ry = solve_1d(y0, t1, y1, t2, y2)
        if ry is None:
            continue
        vy, ay = ry
        if not (vx_lo <= vy <= vx_hi and ax_lo <= ay <= ax_hi):
            continue
        if (vx, vy, ax, ay) in seen:
            continue
        seen.add((vx, vy, ax, ay))
        # Check all frames
        coords = []
        ok = True
        for t, pset in frame_sets:
            px = x0 + vx * t + ax * t * (t - 1) // 2
            py = y0 + vy * t + ay * t * (t - 1) // 2
            if (px, py) not in pset:
                ok = False
                break
            coords.append((px, py))
        if ok:
            sols.append((x0, y0, vx, vy, ax, ay, coords))

print(f"Found {len(sols)} full trajectories:")
for s in sols:
    print(s[:6])
assert len(sols) == 1
x0, y0, vx, vy, ax, ay, coords = sols[0]
ans = f"{x0},{y0},{vx},{vy},{ax},{ay}|{';'.join(f'{x},{y}' for x, y in coords)}"
print("Canonical answer:", ans)

p20 = decrypt_page(20, ans)
print("\n--- PAGE 20 ---")
print(p20)
