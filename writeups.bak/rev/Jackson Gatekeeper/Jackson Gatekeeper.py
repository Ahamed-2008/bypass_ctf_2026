#!/usr/bin/env python3
"""Jackson Gatekeeper: run the JGATE4 programs and open all 21 notes."""
import base64
import collections
import hashlib
import hmac
import itertools
import json
import random
import struct
import sys
import zlib

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from z3 import And, Bool, BoolVal, Not, Or, PbEq, SolverFor, is_true, sat, unsat


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def rol(value, count, width):
    count %= width
    mask = (1 << width) - 1
    return ((value << count) | (value >> (width - count))) & mask


# ---------------------------------------------------------------- native VM
def native_step(op, arg, stack, regs, pc):
    s, r, next_pc = stack[:], regs[:], pc + 1
    if op == "PUSH":
        s.append(arg)
    elif op == "LOAD":
        s.append(r[arg % 8])
    elif op == "SAVE":
        r[arg % 8] = s.pop()
    elif op in ("ADD", "SUB", "XOR", "AND", "OR", "MUL"):
        b, a = s.pop(), s.pop()
        s.append({"ADD": a + b, "SUB": a - b, "XOR": a ^ b, "AND": a & b,
                  "OR": a | b, "MUL": a * b}[op] & 0xFFFF)
    elif op == "ROT":
        s.append(rol(s.pop(), arg, 16))
    elif op == "DUP":
        s.append(s[-1])
    elif op == "SWAP":
        s[-1], s[-2] = s[-2], s[-1]
    elif op == "DROP":
        s.pop()
    elif op == "NEG":
        s.append(-s.pop() & 0xFFFF)
    elif op == "SELECT":
        cond, b, a = s.pop(), s.pop(), s.pop()
        s.append(a if cond else b)
    elif op == "JNZ":
        if s.pop():
            next_pc = arg
    return s, r, next_pc


def recover_opcodes(module, operations):
    """Intersect the operations that explain every calibration example."""
    cand = {}
    for ex in module["calibration"]:
        opcode, arg = ex["word"]
        good = set()
        for op in operations:
            try:
                if list(native_step(op, arg, *ex["before"])) == ex["after"]:
                    good.add(op)
            except IndexError:  # operation would underflow the stack
                pass
        cand[opcode] = cand.get(opcode, set(operations)) & good
    changed = True
    while changed:  # opcodes form a permutation of the operations
        changed = False
        for opcode, ops in cand.items():
            if len(ops) == 1:
                for other, rest in cand.items():
                    if other != opcode and rest & ops:
                        rest -= ops
                        changed = True
    assert all(len(ops) == 1 for ops in cand.values())
    return {opcode: next(iter(ops)) for opcode, ops in cand.items()}


def native_token(info, program):
    operations = list(info["possible_operations"])
    triples = []
    for module in info["modules"]:
        table = recover_opcodes(module, operations)
        for prog in module["programs"]:
            start = prog["offset"]
            code = program[start:start + 3 * prog["words"]]
            s, r, pc = prog["initial_stack"], prog["initial_registers"], 0
            steps = 0
            while pc < prog["words"]:
                arg = code[3 * pc + 1] | code[3 * pc + 2] << 8
                s, r, pc = native_step(table[code[3 * pc]], arg, s, r, pc)
                steps += 1
                assert steps < 10 ** 6
            triples.append([s, r, pc])
    return sha(json.dumps(triples, separators=(",", ":")))


def open_page(notebook, page, previous):
    salt = bytes.fromhex(notebook["salt"])
    key = hashlib.sha256(previous.encode() + salt).digest()
    body = base64.b64decode(page["body"])
    stream, counter = b"", 0
    while len(stream) < len(body):
        block = struct.pack(">HI", page["number"], counter)
        stream += hmac.new(key, block, hashlib.sha256).digest()
        counter += 1
    plain = zlib.decompress(bytes(x ^ y for x, y in zip(body, stream)))
    assert hashlib.sha256(plain).hexdigest() == page["sha256"]
    return plain


# ----------------------------------------------- shared by notes 1 and 3
OPS7 = "XOR ADD ROL SWAP MIX MUL XORMIX".split()


def run8(r, op, a, b, inverse=False):
    if op == "XOR":
        r[a] ^= b
    elif op == "ADD":
        r[a] = (r[a] + (-b if inverse else b)) & 255
    elif op == "ROL":
        r[a] = rol(r[a], -(b % 8) if inverse else b, 8)
    elif op == "SWAP":
        r[a], r[b] = r[b], r[a]
    elif op == "MIX":
        r[a] = (r[a] + (-r[b] if inverse else r[b])) & 255
    elif op == "MUL":
        m = (b | 1) & 255
        r[a] = r[a] * (pow(m, -1, 256) if inverse else m) & 255
    else:
        r[a] ^= r[b]


def solve_export_vm(size, traces, program, exported):
    """Try all 7! opcode maps; a right one yields a register permutation."""
    codes = sorted({i[0] for t in traces for i in t[1]}
                   | {i[0] for i in program})
    for perm in itertools.permutations(OPS7):
        table = dict(zip(codes, perm))
        cand = [set(range(size)) for _ in range(size)]
        for before, ins, after in traces:
            r = list(before)
            for o, a, b in ins:
                run8(r, table[o], a, b)
            for i in range(size):
                cand[i] = {k for k in cand[i] if r[k] == after[i]}
            if not all(cand):
                break
        if all(cand):
            assert all(len(c) == 1 for c in cand)
            order = [min(c) for c in cand]
            r = [0] * size
            for i in range(size):
                r[order[i]] = exported[i]
            for o, a, b in reversed(program):
                run8(r, table[o], a, b, True)
            names = ",".join(f"{k}:{table[k]}" for k in codes)
            return bytes(r).hex(), ",".join(map(str, order)), names
    raise ValueError("no opcode map fits")


def note1(ev):
    traces = [(bytes.fromhex(t["before"]), t["instructions"],
               bytes.fromhex(t["exported_after"]))
              for t in ev["calibration.json"]["json"]["compound_traces"]]
    prog = ev["program.json"]["json"]
    return "|".join(solve_export_vm(
        20, traces, prog["instructions"],
        bytes.fromhex(prog["exported_terminal"])))


def note2(ev):
    data = ev["compound-traces.json"]["json"]
    states, symbols = data["states"], data["input_symbols"]
    n = len(states)
    first = {}
    for t in data["traces"]:
        key = (states.index(t["start"]), symbols.index(t["inputs"][0]))
        assert first.setdefault(key, t["outputs"][0]) == t["outputs"][0]
    assert len(first) == 4 * n
    solver = SolverFor("QF_FD")
    nxt = [[[Bool(f"n{s}_{i}_{d}") for d in range(n)] for i in range(4)]
           for s in range(n)]
    for s in range(n):
        for i in range(4):
            solver.add(PbEq([(v, 1) for v in nxt[s][i]], 1))
    for num, t in enumerate(data["traces"]):
        cur = [BoolVal(states[d] == t["start"]) for d in range(n)]
        for pos, ch in enumerate(t["inputs"]):
            i = symbols.index(ch)
            # second emissions are unreliable, so they are not constrained
            if pos > 1:
                solver.add(Or([cur[s] for s in range(n)
                               if first[s, i] == t["outputs"][pos]]))
            new = [Bool(f"t{num}_{pos}_{d}") for d in range(n)]
            for d in range(n):
                solver.add(new[d] == Or(
                    [And(cur[s], nxt[s][i][d]) for s in range(n)]))
            cur = new
        solver.add(cur[states.index(t["end"])])
    assert solver.check() == sat
    model = solver.model()
    table = [[next(d for d in range(n) if is_true(model.eval(nxt[s][i][d])))
              for i in range(4)] for s in range(n)]
    solver.add(Or([Not(nxt[s][i][table[s][i]])
                   for s in range(n) for i in range(4)]))
    assert solver.check() == unsat  # the table is unique
    rows = "\n".join(
        f"{states[s]},{symbols[i]},{first[s, i]},{states[table[s][i]]}"
        for s in range(n) for i in range(4))
    rec = ev["recording.json"]["json"]
    state, text = states.index(rec["initial"]), ""
    for out in rec["encoded"]:
        i, = [i for i in range(4) if first[state, i] == out]
        text += symbols[i]
        state = table[state][i]
    assert states[state] == rec["terminal"]
    assert zlib.crc32(text.encode()) == rec["crc32"]
    return text + "|" + sha(rows)


def note3(ev):
    fixtures = ev["assembler-fixtures.json"]["json"]["fixtures"]
    ranked = []
    for order in itertools.permutations(range(3)):
        masks, score = [], 0
        for k in range(3):
            value, count = collections.Counter(
                bytes.fromhex(f["packed"])[k] ^ f["logical"][order[k]]
                for f in fixtures).most_common(1)[0]
            masks.append(value)
            score += count
        ranked.append((score, order, masks))
    _, order, masks = max(ranked)

    def unpack(raw):
        out = []
        for n in range(0, len(raw), 3):
            fields = [0] * 3
            for k in range(3):
                fields[order[k]] = raw[n + k] ^ masks[k]
            out.append(fields)
        return out

    traces = [(bytes.fromhex(t["before"]),
               unpack(bytes.fromhex(t["packed_stream"])),
               bytes.fromhex(t["exported_after"]))
              for t in ev["compound-traces.json"]["json"]["traces"]]
    program = unpack(base64.b64decode(ev["program.bin"]["base64"]))
    regs, perm, names = solve_export_vm(
        16, traces, program,
        bytes.fromhex(ev["terminal.json"]["json"]["exported"]))
    return "|".join([regs, ",".join(map(str, order)),
                     ",".join(map(str, masks)), perm, names])


def note4(ev):
    e = ev["projection.json"]["json"]
    width, n = e["width"], e["width"] * e["height"]
    meas, k = e["measurements"], len(e["measurements"])
    rows, low, high = [], [], []

    def add(row, lo, hi):
        rows.append(row)
        low.append(lo)
        high.append(hi)

    for i, total in enumerate(e["row_totals"]):
        row = np.zeros(n + k)
        row[i * width:(i + 1) * width] = 1
        add(row, total, total)
    for i, total in enumerate(e["column_totals"]):
        row = np.zeros(n + k)
        row[i:n:width] = 1
        add(row, total, total)
    for j, m in enumerate(meas):  # binary flag j disables equation j
        row = np.zeros(n + k)
        row[:n] = m["mask"]
        upper, lower = row.copy(), row.copy()
        upper[n + j], lower[n + j] = -400, 400
        add(upper, -np.inf, m["reading"])
        add(lower, m["reading"], np.inf)
    row = np.zeros(n + k)
    row[n:] = 1
    add(row, e["faults"], e["faults"])
    res = milp(np.zeros(n + k),
               constraints=LinearConstraint(np.array(rows), low, high),
               integrality=np.ones(n + k),
               bounds=Bounds(0, [e["max_cell"]] * n + [1] * k))
    grid = np.rint(res.x).astype(int)[:n]
    bad = sorted(m["id"] for m in meas
                 if np.dot(m["mask"], grid) != m["reading"])
    assert len(bad) == e["faults"]
    return "".join(map(str, grid)) + "|" + ",".join(bad)


def note5(ev):
    e = ev["network.json"]["json"]
    n, cal = len(e["nodes"]), e["label_calibration"]
    perm = [int(np.argmax([sum(c[1][i] == c[0][j] for c in cal)
                           for j in range(n)])) for i in range(n)]
    assert len(set(perm)) == n
    probes = np.array([t["probe"] for t in e["probe_tests"]])
    seen = np.array([t["measured"] for t in e["probe_tests"]])
    k = len(probes)
    adj = np.zeros((n, n), int)
    for i in range(n):  # one sparse-error recovery per output channel
        vertex = perm[i]
        rows, low, high = [], [], []
        for t in range(k):
            row = np.zeros(n + k)
            row[:n] = probes[t]
            upper, lower = row.copy(), row.copy()
            upper[n + t], lower[n + t] = -300, 300
            rows += [upper, lower]
            low += [-np.inf, seen[t, i]]
            high += [seen[t, i], np.inf]
        ub = np.ones(n + k)
        ub[vertex] = 0  # no self-loops
        res = milp(np.r_[np.zeros(n), np.ones(k)],
                   constraints=LinearConstraint(np.array(rows), low, high),
                   integrality=np.ones(n + k), bounds=Bounds(0, ub))
        x = np.rint(res.x).astype(int)
        adj[vertex] = x[:n]
        assert x[n:].sum() <= e["max_corrupt_per_channel"]
    assert (adj == adj.T).all()
    edges = ",".join(f"V{a:02d}>V{b:02d}" for a in range(n)
                     for b in range(a + 1, n) if adj[a, b])
    return edges + "|" + ",".join(map(str, perm))


def note6(ev):
    e = ev["logic-samples.json"]["json"]
    examples = e["examples"]
    monomials = ([0] + [1 << i for i in range(8)]
                 + [(1 << i) | (1 << j)
                    for i, j in itertools.combinations(range(8), 2)])

    def row_of(x):
        return sum(1 << k for k, m in enumerate(monomials) if x & m == m)

    rows = [row_of(x) for x, _ in examples]
    rng = random.Random(1)

    def fit(bit):  # random full-rank subsets, keep the fewest mismatches
        data = [(r, (y >> bit) & 1) for r, (_, y) in zip(rows, examples)]
        best = (len(data) + 1, None)
        for _ in range(4000):
            rng.shuffle(data)
            pivots = {}
            for r, v in data:
                for p, (pr, pv) in pivots.items():
                    if r >> p & 1:
                        r ^= pr
                        v ^= pv
                if r:
                    p = r.bit_length() - 1
                    for q, (qr, qv) in list(pivots.items()):
                        if qr >> p & 1:
                            pivots[q] = (qr ^ r, qv ^ v)
                    pivots[p] = (r, v)
                    if len(pivots) == len(monomials):
                        break
            coeff = sum(1 << p for p, (_, v) in pivots.items() if v)
            errors = sum((bin(r & coeff).count("1") & 1) != v
                         for r, v in data)
            if errors < best[0]:
                best = (errors, coeff)
        return best[1]

    coeffs = [fit(b) for b in range(8)]
    table = [sum((bin(row_of(x) & coeffs[b]).count("1") & 1) << b
                 for b in range(8)) for x in range(256)]
    assert len(set(table)) == 256
    inverse = {y: x for x, y in enumerate(table)}
    text = bytes(inverse[c] for c in e["ciphertext"])
    assert zlib.crc32(text) == e["crc32"]
    return text.decode() + "|" + bytes(table).hex()


def note7(ev):
    e = ev["experiments.json"]["json"]
    funcs = {
        "ADD": lambda a, b: a + b, "SUB": lambda a, b: a - b,
        "MUL": lambda a, b: a * b, "XOR": lambda a, b: a ^ b,
        "ROL": lambda a, b: rol(a, b, 8),
        "MIX": lambda a, b: 3 * a + 5 * b}

    def evaluate(expr, table):
        stack = []
        for token in expr:
            if isinstance(token, str):
                b, a = stack.pop(), stack.pop()
                stack.append(funcs[table[token]](a, b) & 255)
            else:
                stack.append(token)
        assert len(stack) == 1
        return stack[0]

    good = len(e["calibration"]) - e["faults"]
    for perm in itertools.permutations(funcs):
        table = dict(zip(e["operators"], perm))
        if sum(evaluate(c["expression"], table) == c["result"]
               for c in e["calibration"]) == good:
            text = bytes(evaluate(x, table) for x in e["program"])
            assert zlib.crc32(text) == e["crc32"]
            return text.decode() + "|" + ",".join(
                f"{k}:{table[k]}" for k in sorted(table))
    raise ValueError("no operator map fits")


def note8(ev):
    e = ev["spectrum-graph.json"]["json"]
    costs, n = e["costs"], len(e["costs"])
    adj = [[a if b == v else b for a, b in e["edges"] if v in (a, b)]
           for v in range(n)]
    best = [10 ** 9, None]

    def search(v, chosen, total):
        bound = total
        for u in range(v, n):
            options = [costs[u][k] for k in range(4)
                       if all(w >= v or chosen[w] != k for w in adj[u])]
            if not options:
                return
            bound += min(options)
        if bound >= best[0]:  # strict: keeps the lexicographic first
            return
        if v == n:
            best[:] = [total, chosen[:]]
            return
        for k in range(4):
            if all(w >= v or chosen[w] != k for w in adj[v]):
                chosen.append(k)
                search(v + 1, chosen, total + costs[v][k])
                chosen.pop()

    search(0, [], 0)
    return f"{best[0]}|" + "".join(map(str, best[1]))


def note9(ev):
    e = ev["observations.json"]["json"]
    table = {(s, o): (i, n) for s, i, o, n in e["probes"]}
    assert len(table) == len(e["probes"])
    state, text = 0, ""
    for out in e["target"]:
        symbol, state = table[state, out]
        text += str(symbol)
    assert sha(text) == e["answer_sha256"]
    return text


def note10(ev):
    e = ev["observations.json"]["json"]
    p, probes = e["p"], e["probes"]
    votes = collections.Counter()
    for (s, i, t), (u, j, v) in itertools.combinations(probes, 2):
        det = (s * j - u * i) % p
        if det:
            inv = pow(det, -1, p)
            votes[((t * j - v * i) * inv % p,
                   (s * v - u * t) * inv % p)] += 1
    (a, b), _ = votes.most_common(1)[0]
    state = e["terminal"]
    for x in reversed(e["inputs"]):
        state = (state - b * x) * pow(a, -1, p) % p
    assert sha(str(state)) == e["answer_sha256"]
    return str(state)


def note11(ev):
    e = ev["observations.json"]["json"]
    cells = list(map(int, e["terminal"]))
    for i, j, c in reversed(e["operations"]):
        assert i != j
        cells[i] -= c * cells[j] ** 2
    text = ",".join(map(str, cells))
    assert sha(text) == e["answer_sha256"]
    return text


def note12(ev):
    e = ev["observations.json"]["json"]
    # for each output bit: (mismatches, source input bit, XOR bit)
    best = [min((sum(((x >> i) ^ (y >> o)) & 1 != m for x, y in e["probes"]),
                 i, m) for i in range(32) for m in (0, 1))
            for o in range(32)]
    assert len({i for _, i, _ in best}) == 32
    raw = b"".join(struct.pack("<I", sum(
        (((y >> o) & 1) ^ best[o][2]) << best[o][1] for o in range(32)))
        for y in e["target"])
    assert hashlib.sha256(raw).hexdigest() == e["answer_sha256"]
    return raw.decode()


def note13(ev):
    e = ev["observations.json"]["json"]
    p, table = e["p"], {}
    for letter in set(e["program"]):
        data = [(x, y) for name, x, y in e["probes"] if name == letter]
        for (x, y), (u, v) in itertools.combinations(data, 2):
            if x == u:
                continue
            a = (y - v) * pow(x - u, -1, p) % p
            b = (y - a * x) % p
            if all((a * s + b - t) % p == 0 for s, t in data):
                table[letter] = (a, b)
                break
    state = e["terminal"]
    for letter in reversed(e["program"]):
        a, b = table[letter]
        state = (state - b) * pow(a, -1, p) % p
    assert sha(str(state)) == e["answer_sha256"]
    return str(state)


def note14(ev):
    e = ev["observations.json"]["json"]

    def run(r, op, a, b, inverse=False):
        if op == "XOR":
            r[a] ^= b
        elif op == "ADD":
            r[a] = (r[a] + (-b if inverse else b)) & 0xFFFF
        elif op == "ROT":
            r[a] = rol(r[a], -(b % 16) if inverse else b, 16)
        elif op == "SWAP":
            r[a], r[b] = r[b], r[a]
        elif op == "MIX":
            assert a != b or not inverse
            r[a] = (r[a] + (-r[b] if inverse else r[b])) & 0xFFFF
        elif op == "MUL":
            m = 2 * b + 1
            r[a] = r[a] * (pow(m, -1, 65536) if inverse else m) & 0xFFFF
        else:
            assert a != b or not inverse
            r[a] ^= r[b] & 0xFFF0

    codes = sorted({i[0] for i in e["program"]})
    for perm in itertools.permutations(
            "XOR ADD ROT SWAP MIX MUL ANDXOR".split()):
        table = dict(zip(codes, perm))
        for before, ins, after in e["probes"]:
            r = before[:]
            for o, a, b in ins:
                run(r, table[o], a, b)
            if r != after:
                break
        else:
            r = e["terminal"][:]
            for o, a, b in reversed(e["program"]):
                run(r, table[o], a, b, True)
            text = ",".join(map(str, r))
            assert sha(text) == e["answer_sha256"]
            return text
    raise ValueError("no opcode map fits")


def note15(ev):
    e = ev["observations.json"]["json"]

    def run(r, mod, a, b, c, sign):
        assert len({a, b, c}) == 3
        if r[b] % mod < r[c] % mod:
            r[a] = (r[a] + sign * r[b]) & 255
        else:
            r[a] ^= r[c]

    codes = sorted({i[0] for i in e["program"]})
    for perm in itertools.permutations([3, 5, 7, 11]):
        table = dict(zip(codes, perm))
        for before, ins, after in e["probes"]:
            r = before[:]
            for o, *args in ins:
                run(r, table[o], *args, 1)
            if r != after:
                break
        else:
            r = e["terminal"][:]
            for o, *args in reversed(e["program"]):
                run(r, table[o], *args, -1)
            text = bytes(r).hex()
            assert sha(text) == e["answer_sha256"]
            return text
    raise ValueError("no modulus map fits")


def note16(ev):
    e = ev["sensor.json"]["json"]
    impulses, readings = e["impulses"], e["readings"]
    n = len(impulses)

    def span(key):
        return np.arange(e[key][0], e[key][1] + 1)

    x0, v0 = [a.ravel() for a in np.meshgrid(
        span("initial_x_bounds"), span("initial_v_bounds"), indexing="ij")]
    low, high = e["final_velocity_bounds"]
    found = []
    for d in span("divisors"):
        x, v, history = x0.copy(), v0.copy(), []
        for t in range(n):
            v = v + impulses[t] - x // d
            x = x + v
            history.append(x.copy())
        history = np.array(history)
        ok = (x == e["final_position"]) & (v >= low) & (v <= high)
        for i in np.nonzero(ok)[0]:
            for k in range(e["clock_shifts"][0], e["clock_shifts"][1] + 1):
                for gain in e["gain_options"]:
                    if not all(0 <= r["tick"] + k < n for r in readings):
                        continue
                    pred = [gain * int(history[r["tick"] + k, i])
                            for r in readings]
                    bias, count = collections.Counter(
                        r["sensor"] - p
                        for r, p in zip(readings, pred)).most_common(1)[0]
                    if (count == len(readings) - e["corrupt_count"]
                            and e["bias_bounds"][0] <= bias
                            <= e["bias_bounds"][1]):
                        bad = sorted(r["tick"] for r, p in zip(readings, pred)
                                     if r["sensor"] != p + bias)
                        found.append(
                            f"{x0[i]},{v0[i]},{d},{v[i]},{k},{gain},{bias}|"
                            + ",".join(map(str, bad)))
    assert len(found) == 1
    return found[0]


def note17(ev):
    cal = ev["calibration.json"]["json"]
    a_set = ev["instrument-a.json"]["json"]
    b_set = ev["instrument-b.json"]["json"]
    q = cal["quantum"]
    perm = [max(range(8), key=lambda k: sum(
        p["sensor_b"][j] == p["canonical"][k] for p in cal["feature_pairs"]))
        for j in range(8)]
    assert len(set(perm)) == 8
    gains = [(g, b) for g in cal["gain_options"]
             for b in range(cal["bias_bounds"][0], cal["bias_bounds"][1] + 1)
             if sum((g * r["level"] + b) // q * q != r["reading"]
                    for r in cal["gain_calibration"]) == cal["gain_faults"]]
    xa = np.array([[1] + r["features"] for r in a_set["rows"]])
    ya = np.array([r["reading"] for r in a_set["rows"]])
    xb = []
    for r in b_set["rows"]:
        z = [0] * 8
        for j, k in enumerate(perm):
            z[k] = r["features"][j]
        xb.append([1] + z)
    xb = np.array(xb)
    yb = np.array([r["reading"] for r in b_set["rows"]])
    rng = np.random.default_rng(1)
    seen = set()
    for _ in range(100000):
        pick = rng.choice(len(ya), 9, replace=False)
        try:
            w = np.linalg.solve(xa[pick], ya[pick])
        except np.linalg.LinAlgError:
            continue
        wi = np.rint(w).astype(int)
        if (np.abs(w - wi).max() > 1e-6 or np.abs(wi).max() > 27
                or tuple(wi) in seen):
            continue
        seen.add(tuple(wi))
        ok_a = xa @ wi == ya
        for g, b in gains:
            ok_b = (g * (xb @ wi) + b) // q * q == yb
            if (ok_a.sum() == len(ya) - a_set["bad_count"]
                    and ok_b.sum() == len(yb) - b_set["bad_count"]):
                bad = sorted(
                    [r["id"] for r, ok in zip(a_set["rows"], ok_a) if not ok]
                    + [r["id"] for r, ok in zip(b_set["rows"], ok_b)
                       if not ok])
                return "|".join([",".join(map(str, wi)),
                                 ",".join(map(str, perm)),
                                 f"{g},{b}", ",".join(bad)])
    raise ValueError("no model fits")


def note18(ev):
    e = ev["loom.json"]["json"]
    width = e["width"]
    mask = (1 << width) - 1

    def f(x, rule):
        left, right = rol(x, 1, width), rol(x, width - 1, width)
        out = 0
        for n in range(8):
            if rule >> n & 1:
                out |= ((left if n & 4 else ~left) & (x if n & 2 else ~x)
                        & (right if n & 1 else ~right))
        return out & mask

    for rule in range(256):
        for shift in range(width):
            for c in e["calibration"]:
                a, b = c["initial"]
                for _ in range(c["steps"]):
                    a, b = b, a ^ f(b, rule)
                if [rol(a, shift, width),
                        rol(b, shift, width)] != c["exported"]:
                    break
            else:
                a, b = [rol(x, -shift, width) for x in e["exported_terminal"]]
                for _ in range(e["main_steps"]):
                    a, b = b ^ f(a, rule), a
                return f"{rule},{shift},{a},{b}"
    raise ValueError("no rule fits")


def note19(ev):
    e = ev["parse.json"]["json"]
    terms, n = e["terminals"], len(e["terminals"])
    chart = {}
    for i, x in enumerate(terms):
        chart[i, i + 1] = {s: (e["leaf_costs"][s][x], f"{s}({x})")
                           for s in e["symbols"]}
    for length in range(2, n + 1):  # CYK keeping (cost, text) minima
        for i in range(n - length + 1):
            cell = {}
            for k in range(i + 1, i + length):
                for p, left, right, cost in e["rules"]:
                    if left in chart[i, k] and right in chart[k, i + length]:
                        a = chart[i, k][left]
                        b = chart[k, i + length][right]
                        v = (a[0] + b[0] + cost, f"{p}({a[1]},{b[1]})")
                        if p not in cell or v < cell[p]:
                            cell[p] = v
            chart[i, i + length] = cell
    cost, tree = chart[0, n][e["root"]]
    return f"{cost}|{tree}"


def note20(ev):
    e = ev["observations.json"]["json"]

    def vote(order, k):
        return collections.Counter(
            phys[k] ^ logical[order[k]]
            for logical, phys in e["assembly"]).most_common(1)[0]

    _, order = max((sum(vote(o, k)[1] for k in range(4)), o)
                   for o in itertools.permutations(range(4)))
    masks = [vote(order, k)[0] for k in range(4)]

    def unpack(word):
        fields = [0] * 4
        for k in range(4):
            fields[order[k]] = word[k] ^ masks[k]
        return fields

    traces = [(b, [unpack(w) for w in ins], a) for b, ins, a in e["traces"]]
    program = [unpack(w) for w in e["program"]]
    codes = sorted({i[0] for i in program})

    def run(r, op, a, b, c, inverse=False):
        a, b, c = a & 15, b & 15, c & 15
        if op == "X":
            assert not inverse or a not in (b, c)
            r[a] ^= r[b] ^ r[c]
        elif op == "A":
            assert not inverse or a not in (b, c)
            r[a] = (r[a] + (-1 if inverse else 1) * (r[b] - r[c])) & 255
        elif op == "R":
            assert not inverse or a != b
            count = r[b] & 7
            r[a] = rol(r[a], -count if inverse else count, 8)
        else:
            r[a], r[b] = r[b], r[a]

    for perm in itertools.permutations("XARS"):
        table = dict(zip(codes, perm))
        for before, ins, after in traces:
            r = before[:]
            for o, *args in ins:
                run(r, table[o], *args)
            if r != after:
                break
        else:
            r = e["terminal"][:]
            for o, *args in reversed(program):
                run(r, table[o], *args, True)
            text = bytes(r).hex()
            assert sha(text) == e["answer_sha256"]
            return text
    raise ValueError("no opcode map fits")


SOLVERS = [note1, note2, note3, note4, note5, note6, note7, note8, note9,
           note10, note11, note12, note13, note14, note15, note16, note17,
           note18, note19, note20]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "Jackson_Gatekeeper_1_.bin"
    with open(path, "rb") as handle:
        data = handle.read()
    assert data[:7] == b"JGATE4\0"
    size = struct.unpack_from("<I", data, 7)[0]
    info = json.loads(data[11:11 + size])
    program = data[11 + size:]
    assert len(program) == info["program_bytes"]

    answer = native_token(info, program)
    print("native token:", answer, flush=True)
    notebook = info["notebook"]
    pages = notebook["pages"]
    for number, solver in enumerate(SOLVERS, 1):
        note = json.loads(open_page(notebook, pages[number - 1], answer))
        answer = solver({item["name"]: item for item in note["evidence"]})
        short = answer if len(answer) <= 50 else answer[:47] + "..."
        print(f"note {number:2d}: {short}", flush=True)
    print(open_page(notebook, pages[-1], answer).decode())


if __name__ == "__main__":
    main()
