import json
from collections import Counter
from nb_util import decrypt_page

with open('/working_dir/c_8e446862be05a9b6/page_2.json', 'r') as f:
    p2 = json.load(f)

s = p2['evidence'][0]['json']
imp = s['impulses']
N = len(imp)
final_x = s['final_position']
fv_lo, fv_hi = s['final_velocity_bounds']
ix_lo, ix_hi = s['initial_x_bounds']
iv_lo, iv_hi = s['initial_v_bounds']
d_lo, d_hi = s['divisors']
k_lo, k_hi = s['clock_shifts']
gains = s['gain_options']
b_lo, b_hi = s['bias_bounds']
corrupt_cnt = s['corrupt_count']
readings = s['readings']
M = len(readings)
target_matches = M - corrupt_cnt

print(f"N={N}, M={M}, target_matches={target_matches}, d=[{d_lo},{d_hi}], fv=[{fv_lo},{fv_hi}]")
print("Reading ticks:", sorted(r['tick'] for r in readings))

sols = []
# Wait: is final_position after tick N-1 (so xs[N-1] or xs[N])?
# Let's check: reading ticks are probably 0..N-1 or 1..N.
for d in range(d_lo, d_hi + 1):
    for fv in range(fv_lo, fv_hi + 1):
        # Reverse from final state (x, v) after all N impulses
        x, v = final_x, fv
        # We want x after update at tick t
        xs = [0] * N
        for t in range(N - 1, -1, -1):
            xs[t] = x
            x = x - v
            v = v - imp[t] + (x // d)
        if not (ix_lo <= x <= ix_hi and iv_lo <= v <= iv_hi):
            continue
        init_x, init_v = x, v
        for k in range(k_lo, k_hi + 1):
            # Check bounds of t + k
            ok = True
            for r in readings:
                idx = r['tick'] + k
                if not (0 <= idx < N):
                    ok = False
                    break
            if not ok:
                continue
            for g in gains:
                diffs = [r['sensor'] - g * xs[r['tick'] + k] for r in readings]
                cnt = Counter(diffs)
                bias, mc = cnt.most_common(1)[0]
                if mc >= target_matches and b_lo <= bias <= b_hi:
                    bad_ticks = sorted(r['tick'] for r, diff in zip(readings, diffs) if diff != bias)
                    sols.append((mc, init_x, init_v, d, fv, k, g, bias, bad_ticks))

print(f"Found {len(sols)} candidate solutions:")
for sol in sols:
    print(sol)

if len(sols) >= 1:
    # Filter exact target_matches
    exact = [sol for sol in sols if sol[0] == target_matches]
    print(f"Exact matches ({target_matches}): {len(exact)}")
    if len(exact) == 1:
        mc, ix, iv, d, fv, k, g, bias, bad_ticks = exact[0]
        ans = f"{ix},{iv},{d},{fv},{k},{g},{bias}|{','.join(map(str, bad_ticks))}"
        print("Canonical answer:", ans)
        p3 = decrypt_page(3, ans)
        print("\n--- PAGE 3 ---")
        print(p3[:2000])
        if len(p3) > 2000:
            print(f"... (total length {len(p3)})")
