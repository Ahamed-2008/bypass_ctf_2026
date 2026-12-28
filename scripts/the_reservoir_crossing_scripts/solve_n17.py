import json
from itertools import permutations
from nb_util import decrypt_page

with open('page_17.json') as f:
    p17 = json.load(f)
ev = {e['name']: e['json'] for e in p17['evidence']}
print("Evidence files:", list(ev.keys()))
cal = ev['calibration.json']
traces = cal['compound_traces']
print(f"num traces={len(traces)}")

# Parse traces
parsed = []
opcodes_seen = set()
for tr in traces:
    b = bytes.fromhex(tr['before'])
    a = bytes.fromhex(tr['exported_after'])
    ins = tr['instructions']
    for op, x, y in ins:
        opcodes_seen.add(op)
    parsed.append((b, ins, a))

opcodes = sorted(opcodes_seen)
print("Opcodes:", opcodes)
assert len(opcodes) == 7

# Step 1: Find export_perm: for each canonical reg c, find export slot s such that
# in ALL traces where c is never touched as operand a or b, after[s] == before[c].
c_to_s = {}
for c in range(20):
    untouched = []
    for b, ins, a in parsed:
        touched = False
        for op, x, y in ins:
            if x == c or y == c:
                touched = True
                break
        if not touched:
            untouched.append((b[c], a))
    cands = [s for s in range(20) if all(a[s] == bc for bc, a in untouched)]
    assert len(cands) == 1, f"c={c} cands={cands} (untouched={len(untouched)})"
    c_to_s[c] = cands[0]

s_to_c = [0] * 20
for c, s in c_to_s.items():
    s_to_c[s] = c
assert len(set(s_to_c)) == 20
print("export_perm (canonical indices in export-slot order):", s_to_c)

# Reorder exported_after into canonical after!
canon_traces = []
for b, ins, a in parsed:
    ca = bytes(a[c_to_s[c]] for c in range(20))
    canon_traces.append((b, ins, ca))

def apply_op(r, opname, a, b):
    if opname == 'XOR':
        r[a] ^= b
    elif opname == 'ADD':
        r[a] = (r[a] + b) & 0xFF
    elif opname == 'ROL':
        k = b & 7
        v = r[a]
        r[a] = ((v << k) | (v >> (8 - k))) & 0xFF
    elif opname == 'SWAP':
        r[a], r[b] = r[b], r[a]
    elif opname == 'MIX':
        r[a] = (r[a] + r[b]) & 0xFF
    elif opname == 'MUL':
        r[a] = (r[a] * (b | 1)) & 0xFF
    elif opname == 'XORMIX':
        r[a] ^= r[b]

def inv_op(r, opname, a, b):
    if opname == 'XOR':
        r[a] ^= b
    elif opname == 'ADD':
        r[a] = (r[a] - b) & 0xFF
    elif opname == 'ROL':
        k = b & 7
        v = r[a]
        r[a] = ((v >> k) | (v << (8 - k))) & 0xFF
    elif opname == 'SWAP':
        r[a], r[b] = r[b], r[a]
    elif opname == 'MIX':
        r[a] = (r[a] - r[b]) & 0xFF
    elif opname == 'MUL':
        inv = pow(b | 1, -1, 256)
        r[a] = (r[a] * inv) & 0xFF
    elif opname == 'XORMIX':
        r[a] ^= r[b]

OPNAMES = ['XOR', 'ADD', 'ROL', 'SWAP', 'MIX', 'MUL', 'XORMIX']

# Quick filter: find traces containing ONLY ONE distinct opcode!
single_op_traces = {op: [] for op in opcodes}
for b, ins, ca in canon_traces:
    ops_in = {op for op, _, _ in ins}
    if len(ops_in) == 1:
        single_op_traces[next(iter(ops_in))].append((b, ins, ca))

possible = {}
for op in opcodes:
    trs = single_op_traces[op]
    if trs:
        cands = []
        for nm in OPNAMES:
            ok = True
            for b, ins, ca in trs:
                r = bytearray(b)
                for _, x, y in ins:
                    apply_op(r, nm, x, y)
                if bytes(r) != ca:
                    ok = False
                    break
            if ok:
                cands.append(nm)
        possible[op] = cands
    else:
        possible[op] = list(OPNAMES)
print("Possible after single-op traces:", possible)

# Backtrack or brute-force remaining permutations
op_map = {}
found_maps = []
def bt(idx, used):
    if idx == 7:
        # Check all traces
        for b, ins, ca in canon_traces:
            r = bytearray(b)
            for op, x, y in ins:
                apply_op(r, op_map[op], x, y)
            if bytes(r) != ca:
                return
        found_maps.append(dict(op_map))
        return
    op = opcodes[idx]
    for nm in possible[op]:
        if nm in used:
            continue
        op_map[op] = nm
        bt(idx + 1, used | {nm})

bt(0, set())
assert len(found_maps) == 1, f"Expected 1 map, got {len(found_maps)}"
op_map = found_maps[0]
print("Recovered opcode map:", op_map)

# Find main program in evidence
for name, content in ev.items():
    if name != 'calibration.json':
        print(f"Main evidence {name}: keys={list(content.keys())}")
        main_data = content

prog = main_data['instructions']
exp_after = bytes.fromhex(main_data['exported_terminal'])
r = bytearray(exp_after[c_to_s[c]] for c in range(20))
for op, x, y in reversed(prog):
    inv_op(r, op_map[op], x, y)

# Double check forward
r_fwd = bytearray(r)
for op, x, y in prog:
    apply_op(r_fwd, op_map[op], x, y)
assert bytes(r_fwd[s_to_c[s]] for s in range(20)) == exp_after

init_hex = r.hex()
perm_str = ','.join(map(str, s_to_c))
op_str = ','.join(f"{op}:{op_map[op]}" for op in sorted(op_map))
ans = f"{init_hex}|{perm_str}|{op_str}"
print("Canonical answer:", ans)

p18 = decrypt_page(18, ans)
print("\n--- PAGE 18 ---")
print(p18[:2000])
if len(p18) > 2000:
    print(f"... (total length {len(p18)})")
