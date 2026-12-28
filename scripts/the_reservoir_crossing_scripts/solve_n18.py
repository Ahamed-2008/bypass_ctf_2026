import json, random, zlib
from fractions import Fraction
from nb_util import decrypt_page

with open('page_18.json') as f:
    p18 = json.load(f)
ev = {e['name']: e['json'] for e in p18['evidence']}
print("Evidence:", list(ev.keys()))
cal = ev['impulse-calibration.json']
trials = cal['trials']
faults = cal['faults']
L = cal['kernel_length']
c_lo, c_hi = cal['coefficient_range']
b_lo, b_hi = cal['bias_range']
target_inliers = len(trials) - faults
print(f"trials={len(trials)}, faults={faults}, target_inliers={target_inliers}")

# Unknowns: c[1..8], bias (9 unknowns, since c[0] == 1)
# Equation: sum_{k=1..8} x[k]*c[k] + bias = y - x[0]
def solve_9(sample):
    # Gaussian elimination with Fraction
    mat = []
    for xs, y in sample:
        row = [Fraction(xs[k]) for k in range(1, L)] + [Fraction(1), Fraction(y - xs[0])]
        mat.append(row)
    n = L
    for col in range(n):
        piv = None
        for r in range(col, n):
            if mat[r][col] != 0:
                piv = r
                break
        if piv is None:
            return None
        mat[col], mat[piv] = mat[piv], mat[col]
        pv = mat[col][col]
        mat[col] = [v / pv for v in mat[col]]
        for r in range(n):
            if r != col and mat[r][col] != 0:
                f = mat[r][col]
                mat[r] = [mat[r][c] - f * mat[col][c] for c in range(n + 1)]
    sol = [mat[r][n] for r in range(n)]
    if any(v.denominator != 1 for v in sol):
        return None
    ints = [int(v) for v in sol]
    cs = [1] + ints[:-1]
    bias = ints[-1]
    if not (all(c_lo <= c <= c_hi for c in cs) and b_lo <= bias <= b_hi):
        return None
    return cs, bias

random.seed(42)
kernel = None
for _ in range(5000):
    samp = random.sample(trials, L)
    res = solve_9(samp)
    if res is None:
        continue
    cs, bias = res
    inliers = sum(1 for xs, y in trials if sum(c * x for c, x in zip(cs, xs)) + bias == y)
    if inliers >= target_inliers:
        kernel = (cs, bias, inliers)
        break

assert kernel is not None, "Failed to recover kernel!"
cs, bias, inliers = kernel
print(f"Recovered kernel={cs}, bias={bias} ({inliers}/{len(trials)} inliers)")

# Find capture file
cap_name = [k for k in ev if k != 'impulse-calibration.json'][0]
cap = ev[cap_name]
print(f"Capture {cap_name}: keys={list(cap.keys())}")
for k in cap:
    if k != 'capture' and k != 'samples':
        print(f"  {k}: {cap[k]}")

y_raw = cap.get('capture') or cap.get('samples') or cap.get('outputs')
hist = cap.get('history_oldest_first') or cap.get('prefix') or cap.get('seed')
expected_crc = cap.get('message_crc32') or cap.get('crc')
if isinstance(expected_crc, str):
    expected_crc = int(expected_crc, 16) if expected_crc.startswith('0x') or any(ch in 'abcdefABCDEF' for ch in expected_crc) else int(expected_crc)

M = len(y_raw)
found = []
for rot in range(M):
    y = y_raw[rot:] + y_raw[:rot]
    buf = list(hist)
    ok = True
    for yi in y:
        # yi = x_n + sum_{k=1..8} cs[k] * buf[-k] + bias
        xn = yi - bias - sum(cs[k] * buf[-k] for k in range(1, L))
        if not (32 <= xn <= 126):
            ok = False
            break
        buf.append(xn)
    if ok:
        msg = bytes(buf[len(hist):])
        crc = zlib.crc32(msg) & 0xFFFFFFFF
        print(f"  rot={rot}: crc={crc:#x} msg={msg.decode('ascii')}")
        if expected_crc is None or crc == expected_crc:
            found.append((rot, msg.decode('ascii')))

assert len(found) == 1, f"Expected 1 valid rotation, got {len(found)}"
msg = found[0][1]
ans = f"{msg}|{','.join(map(str, cs + [bias]))}"
print("Canonical answer:", ans)

p19 = decrypt_page(19, ans)
print("\n--- PAGE 19 ---")
print(p19[:2000])
if len(p19) > 2000:
    print(f"... (total length {len(p19)})")
