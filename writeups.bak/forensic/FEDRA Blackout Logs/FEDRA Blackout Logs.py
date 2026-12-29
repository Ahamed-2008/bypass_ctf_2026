import base64
import collections
import functools
import glob
import hashlib
import itertools
import json
import math
import random
import struct
import sys
import zlib
from fractions import Fraction

import numpy as np
from ortools.sat.python import cp_model
from rapidfuzz.distance import Levenshtein

SECTOR = 512
BLOCK = 1024


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def crc_ok(buf, n, fmt=">I"):
    return zlib.crc32(buf[:n]) == struct.unpack(fmt, buf[n:n + 4])[0]


def xor(*bufs):
    acc = 0
    for b in bufs:
        acc ^= int.from_bytes(b, "big")
    return acc.to_bytes(len(bufs[0]), "big")


def only(items):
    items = list(items)
    assert len(items) == 1, f"expected one result, got {len(items)}"
    return items[0]


def load(files, name):
    return json.loads(files[name])


def folder(files, prefix):
    return {k[len(prefix):]: v for k, v in files.items() if k.startswith(prefix)}


def solve_mod(rows, rhs, p):
    n = len(rows)
    m = [list(r) + list(v) for r, v in zip(rows, rhs)]
    for c in range(n):
        k = next(r for r in range(c, n) if m[r][c] % p)
        m[c], m[k] = m[k], m[c]
        inv = pow(m[c][c], -1, p)
        m[c] = [v * inv % p for v in m[c]]
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c]
                m[r] = [(a - f * b) % p for a, b in zip(m[r], m[c])]
    return [r[n:] for r in m]


# ---------------------------------------------------------------- layer 1
def rebuild_store(raw):
    start = raw.index(b"{")
    hdr, used = json.JSONDecoder().raw_decode(raw[start:start + 20000].decode("latin1"))
    cal = dict(hdr["calibration"])
    mask = cal[0]
    wire = [cal[1 << i] ^ mask for i in range(16)]

    def tag(logical):
        t = mask
        for i in range(16):
            if logical >> i & 1:
                t ^= wire[i]
        return t

    assert all(tag(l) == p for l, p in cal.items())

    recs = {}
    size = 12 + BLOCK + 4
    pos = start + used
    while (pos := raw.find(b"BSEC", pos)) >= 0:
        r = raw[pos:pos + size]
        if len(r) == size and crc_ok(r, size - 4, "<I"):
            t, gen, kind = struct.unpack("<HHB", r[4:9])
            recs[t, gen, kind] = r[12:-4]
            pos += size
        else:
            pos += 4

    def meta(logical, gen, digest, kind):
        body = recs[tag(logical), gen, kind]
        assert sha256(body) == digest
        return json.loads(body.rstrip(b"\0"))

    extents = []
    for root in hdr["root"]:
        for child in meta(*root, 5):
            for leaf in meta(*child, 4):
                extents += meta(*leaf, 3)
    extents.sort(key=lambda e: e["extent"])

    out = []
    for e in extents:
        gen = e["generation"]
        lanes = [recs.get((tag(l), gen, 1)) for l in e["lanes"]]
        if None in lanes:
            gap = lanes.index(None)
            parity = recs[tag(e["parity"]), gen, 2]
            lanes[gap] = xor(parity, *(b for i, b in enumerate(lanes) if i != gap))
        data = b"".join(lanes)
        assert sha256(data) == e["digest"]
        out.append(data)
    archive = zlib.decompress(b"".join(out)[:hdr["compressed_length"]])
    assert sha256(archive) == hdr["archive_sha256"]
    return archive


# ---------------------------------------------------------------- layer 2
def walk_dispatch(archive):
    sectors = [archive[i:i + SECTOR] for i in range(0, len(archive), SECTOR)]
    index = {s[50:82]: s for s in sectors if s[:4] == b"HIX2" and crc_ok(s, 82)}
    frags = collections.defaultdict(list)
    for s in sectors:
        if s[:4] == b"PLF2" and crc_ok(s, 25):
            frags[s[4]].append(s[9:25])
    head = archive[6:38]
    parts = {}
    while head != bytes(32):
        s = index[head]
        prev = s[18:50]
        pre = hashlib.sha256(s[4:50])
        hits = []
        for a, b in itertools.product(frags[0], frags[1]):
            payload = xor(a + b, prev)
            h = pre.copy()
            h.update(payload)
            if h.digest() == head:
                hits.append(payload)
        payload = only(hits)
        if payload[:1] == b"D":
            parts[payload[1]] = payload[3:3 + payload[2]]
        head = prev
    return zlib.decompress(b"".join(parts[i] for i in sorted(parts))).decode()


# ---------------------------------------------------------------- layer 3
def collect_stages(archive):
    parts, total = collections.defaultdict(dict), {}
    for i in range(0, len(archive), SECTOR):
        s = archive[i:i + SECTOR]
        if s[:4] != b"PLX4":
            continue
        seq, part, count, size = struct.unpack(">HHHH", s[4:12])
        if size <= SECTOR - 16 and crc_ok(s, 12 + size):
            parts[seq][part] = s[12:12 + size]
            total[seq] = count
    return {q: b"".join(parts[q][i] for i in range(total[q])) for q in parts}


def unseal(sealed, seq, prev):
    seed = b"BA" + struct.pack(">I", seq) + prev.encode()
    return zlib.decompress(xor(sealed, hashlib.shake_256(seed).digest(len(sealed))))


def unpack(blob):
    pos, records = 4, []
    while pos < len(blob):
        hlen, count = struct.unpack(">II", blob[pos:pos + 8])
        pos += 8 + hlen
        files = {}
        for _ in range(count):
            nlen, size = struct.unpack(">HI", blob[pos:pos + 6])
            pos += 6
            name = blob[pos:pos + nlen].decode()
            pos += nlen
            files[name] = blob[pos:pos + size]
            pos += size
        records.append(files)
    return records


# ---------------------------------------------------------------- stage 1
def carve_image(files):
    obs = load(files, "observations.json")
    image = base64.b64decode(obs["image"])
    head = next(v for k, v in obs.items() if k not in ("image", "answer_sha256") and isinstance(v, str))
    recs, i = {}, 0
    while (i := image.find(bytes.fromhex("9d5352"), i)) >= 0:
        j = i + 3
        if j + 23 <= len(image):
            e = j + 23 + image[j + 22]
            body, digest = image[j:e], image[e:e + 16]
            if e + 20 <= len(image) and crc_ok(image[j:e + 20], e + 16 - j) \
                    and hashlib.sha256(body).digest()[:16] == digest:
                recs[digest] = (image[j + 6:j + 22], image[j + 23:e])
        i += 1
    cur, out = bytes.fromhex(head), []
    while cur != bytes(16):
        cur, data = recs[cur]
        out.append(data)
    ans = b"".join(reversed(out)).decode()
    assert sha256(ans.encode()) == obs["answer_sha256"]
    return ans


def split_ledger(files):
    head = load(files, "headers.json")
    sides = []
    for medium in ("amber", "obsidian"):
        drift = collections.Counter(c["raw"] - c["trusted"] for c in head["clock_calibration"]
                                    if c["medium"] == medium).most_common(1)[0][0]
        sides.append([(f["raw_time"] - drift, f["fragment"])
                      for f in load(files, medium + ".json")["fragments"]])
    valid = {}
    for h in head["headers"]:
        near = [{f for t, f in side if abs(t - h["time"]) <= 2} for side in sides]
        for a, b in itertools.product(*near):
            msg = f"{h['id']}|{h['sequence']}|{h['time']}|{a}{b}|{h['parent']}"
            if sha256(msg.encode()) == h["digest"]:
                valid[h["digest"]] = (h["id"], a + b, h["parent"])
    cur, ids, pay = head["terminal"], [], []
    while cur != head["genesis"]:
        i, p, cur = valid[cur]
        ids.append(i)
        pay.append(p)
    return ",".join(ids[::-1]) + "|" + sha256("".join(pay[::-1]).encode())


# ---------------------------------------------------------------- stage 2
def crew_schedule(files):
    s = load(files, "schedule.json")
    jobs, crews, fees = s["jobs"], s["crews"], s["fees"]
    travel, trans, tfee, rate = s["initial_travel"], s["transfer_time"], s["transfer_fee"], s["travel_charge"]
    n = len(jobs)

    def span(job, start):
        begin = max(job["earliest"], start)
        end = begin + job["duration"]
        rig = sum(1 << t for t in range(begin, end)) if job["equipment"] else 0
        return end, rig, end <= job["latest_finish"]

    options = []
    for c in range(len(crews)):
        opts = []
        for x, y in itertools.permutations(range(n), 2):
            if fees[c][x] is None or fees[c][y] is None:
                continue
            e1, r1, ok1 = span(jobs[x], crews[c]["ready"] + travel[c][x])
            e2, r2, ok2 = span(jobs[y], e1 + trans[x][y])
            if ok1 and ok2:
                cost = fees[c][x] + fees[c][y] + tfee[x][y] + travel[c][x] * rate
                opts.append((cost, x, y, 1 << x | 1 << y, r1 | r2))
        options.append(sorted(opts))

    @functools.lru_cache(None)
    def bound(c, used):
        if c == len(crews):
            return 0
        return min((o[0] + bound(c + 1, used | o[3]) for o in options[c] if not used & o[3]), default=10**9)

    best = (10**9, ())

    def search(c, used, rig, cost, plan):
        nonlocal best
        if c == len(crews):
            best = min(best, (cost, plan))
            return
        for o in options[c]:
            if used & o[3] or rig & o[4] or cost + o[0] + bound(c + 1, used | o[3]) > best[0]:
                continue
            search(c + 1, used | o[3], rig | o[4], cost + o[0], plan + (o[1:3],))

    search(0, 0, 0, 0, ())
    return "|".join(f"C{c:02d}:J{x:02d}>J{y:02d}" for c, (x, y) in enumerate(best[1])) + f"|{best[0]}"


def broken_directory(files):
    card = load(files, "directory-card.json")
    blocks = collections.defaultdict(set)
    for raw in folder(files, "fragments/").values():
        t1, o1, n1, c1 = struct.unpack("<BBHI", raw[:8])
        c2, o2, t2, n2 = struct.unpack(">IBBH", raw[:8])
        for tag, order, size, crc, swap in ((t1, o1, n1, c1, 0), (t2, o2, n2, c2, 1)):
            body = raw[8:]
            if len(body) != size or size % 2:
                continue
            key = (tag ^ order * 29) & 255
            body = bytes(b ^ key for b in body)
            runs, vals = body[swap::2], body[1 - swap::2]
            out, acc = bytearray(), 0
            for v in b"".join(bytes([v]) * r for r, v in zip(runs, vals)):
                acc ^= v
                out.append(acc)
            if 0 not in runs and zlib.crc32(out) == crc:
                blocks[tag, order].add((crc, bytes(out)))
    found = []

    def walk(i, tag, chain):
        if i == card["blocks"]:
            data = b"".join(c[1] for c in chain)
            if chain[-1][0] == card["terminal_crc32"] and sha256(data) == card["archive_sha256"]:
                found.append(data)
            return
        for b in blocks[tag, i % 8]:
            walk(i + 1, b[0] & 255, chain + [b])

    walk(0, 0, [])
    return only(found).decode()


# ---------------------------------------------------------------- stage 3
def match_registers(files):
    left, right = ([(r["id"], r["signature"]) for r in load(files, f)["records"]]
                   for f in ("left-register.json", "right-register.json"))
    maps = []
    for i in range(5):
        votes = collections.Counter((p, s, y[i] - s * x[p]) for p in range(5) for s in (1, -1)
                                    for _, x in left for _, y in right)
        maps.append(votes.most_common(1)[0][0])
    pairs = {a: only(b for b, y in right if sum(y[i] == s * x[p] + o for i, (p, s, o) in enumerate(maps)) >= 4)
             for a, x in left}
    return ",".join(f"{k}:{pairs[k]}" for k in sorted(pairs))


def repair_inscriptions(files):
    data = load(files, "inscriptions.json")
    size, out = data["original_length"], {}
    for rec in data["records"]:
        copies = rec["copies"]
        crc = int(rec["crc32"], 16) if isinstance(rec["crc32"], str) else rec["crc32"]
        beam, cost, hits = set(copies), {}, set()
        for _ in range(8):
            cand = set(beam)
            for s in beam:
                for i in range(len(s) + 1):
                    near = {c[j] for c in copies for j in range(max(0, i - 2), min(len(c), i + 3))}
                    if i < len(s):
                        cand.add(s[:i] + s[i + 1:])
                        cand |= {s[:i] + ch + s[i + 1:] for ch in near}
                    if len(s) <= size:
                        cand |= {s[:i] + ch + s[i:] for ch in near}
            for s in cand - cost.keys():
                dist = [Levenshtein.distance(s, c) for c in copies]
                cost[s] = sum(dist)
                if len(s) == size and max(dist) <= 2 and zlib.crc32(s.encode()) == crc:
                    hits.add(s)
            if hits:
                break
            beam = set(sorted(cand, key=lambda s: (cost[s], s))[:12])
        out[rec["index"]] = only(hits)
    return "".join(out[i] for i in sorted(out))


# ---------------------------------------------------------------- stage 4
def job_shop(files):
    jobs = load(files, "job-shop.json")["jobs"]

    def step(state, j):
        done, jr, mr = state
        m, d = jobs[j][done[j]]
        end = max(jr[j], mr[m]) + d
        return (done[:j] + (done[j] + 1,) + done[j + 1:], jr[:j] + (end,) + jr[j + 1:], mr[:m] + (end,) + mr[m + 1:])

    @functools.lru_cache(None)
    def best(state):
        ready = [j for j in range(5) if state[0][j] < 3]
        return min(best(step(state, j)) for j in ready) if ready else max(state[1])

    state = ((0,) * 5, (0,) * 5, (0,) * 3)
    span, seq = best(state), []
    for _ in range(15):
        j = next(j for j in range(5) if state[0][j] < 3 and best(step(state, j)) <= span)
        seq.append(j)
        state = step(state, j)
    return f"{span}|" + ",".join(map(str, seq))


def quadratic_clocks(files):
    obs = load(files, "observations.json")
    ties = collections.defaultdict(set)
    for clock, t, local in obs["tie_points"]:
        ties[clock].add((t, local))
    fit = {}
    for clock, pts in ties.items():
        score = {}
        for (x, u), (y, v), (z, w) in itertools.combinations(sorted(pts), 3):
            if x == y or y == z:
                continue
            a = (Fraction(w - v, z - y) - Fraction(v - u, y - x)) / (z - x)
            b = Fraction(v - u, y - x) - a * (x + y)
            if a > 0 and a.denominator == b.denominator == 1:
                q = (int(a), int(b), int(u - a * x * x - b * x))
                if q not in score:
                    score[q] = sum(q[0] * t * t + q[1] * t + q[2] == l for t, l in pts)
        fit[clock] = max(score, key=score.get)
    out = []
    for clock, local in obs["targets"]:
        a, b, c = fit[clock]
        root = math.isqrt(b * b - 4 * a * (c - local))
        cands = {(-b + r) // (2 * a) for r in (root, -root)}
        out.append(only(t for t in cands if 0 <= t < 100000 and a * t * t + b * t + c == local))
    return ",".join(map(str, out))


# ---------------------------------------------------------------- stage 5
def permuted_base32(files):
    card, table, rows = load(files, "card.json"), {}, {}
    for e in card["examples"]:
        plain = base64.b32encode(bytes.fromhex(e["raw"])).decode().rstrip("=")
        table.update(zip(e["encoded"], plain))
    for r in load(files, "records.json"):
        if zlib.crc32(r["content"].encode()) == r["crc32"]:
            rows[r["order"]] = r["content"]
    text = "".join(table[c] for i in sorted(rows) for c in rows[i])
    data = base64.b32decode(text + "=" * (-len(text) % 8))
    assert sha256(data) == card["archive_sha256"]
    return data[256:304].decode()


def film_scan(files):
    card = load(files, "card.json")
    _, dims, _, px = files["film.ppm"].split(b"\n", 3)
    w, h = map(int, dims.split())
    levels = {sorted(k["samples"])[1]: k["nibble"] for k in card["calibration"]}
    shifts = next(v for k, v in card.items() if isinstance(v, list) and k != "calibration")
    nib = []
    for y in range(h):
        row = px[y * w * 3:(y + 1) * w * 3:3]
        k = shifts[y] % w
        row = row[w - k:] + row[:w - k]
        nib += [only(levels[p] for p in levels if abs(p - v) <= 1) for v in row]
    data = bytes(a << 4 | b for a, b in zip(nib[::2], nib[1::2]))[:card["size"]]
    assert sha256(data) == card["archive_sha256"]
    return data[256:304].decode()


# ---------------------------------------------------------------- stage 6
def chronology(files):
    s = load(files, "chronology.json")
    model = cp_model.CpModel()
    slot = {e: model.NewIntVar(0, len(s["events"]) - 1, e) for e in s["events"]}
    model.AddAllDifferent(list(slot.values()))
    for a, b in s["precedence"]:
        model.Add(slot[a] < slot[b])
    for g in s["groups"]:
        members = sorted(g["members"])
        model.Add(sum(slot[e] for e in members) == g["slot_sum"])
        model.Add(sum((i + 1) * slot[e] for i, e in enumerate(members)) == g["weighted"])
    hits = []

    class Collect(cp_model.CpSolverSolutionCallback):
        def on_solution_callback(self):
            order = ",".join(sorted(slot, key=lambda e: self.Value(slot[e])))
            if zlib.crc32(order.encode()) == s["order_crc32"]:
                hits.append(order)

    solver = cp_model.CpSolver()
    solver.parameters.enumerate_all_solutions = True
    solver.parameters.num_workers = 1
    solver.Solve(model, Collect())
    return only(hits)


def woven_archive(files):
    card, cal = load(files, "archive-card.json"), load(files, "codec-calibration.json")
    alphabet = [None] * 95
    for w in cal["witnesses"]:
        alphabet[w["index"]] = collections.Counter(w["observations"]).most_common(1)[0][0]
    blocks = set()
    for raw in folder(files, "weaves/").values():
        crc, size, parent = struct.unpack(">IHB", raw[:7])
        runs, idx = raw[7::2], raw[8::2]
        if len(runs) != len(idx) or 0 in runs or max(idx) > 94 or sum(runs) != size:
            continue
        table, last = alphabet[:], []
        for r, i in zip(runs, idx):
            for _ in range(r):
                table.insert(0, table.pop(i))
                last.append(table[0])
        order = sorted(range(size), key=lambda i: (last[i], i))
        for start in range(size):
            out, j = bytearray(), start
            for _ in range(size):
                j = order[j]
                out.append(last[j])
            if zlib.crc32(out) == crc:
                blocks.add((parent, crc, bytes(out)))
    found = []

    def walk(i, parent, chain):
        if i == card["parts"]:
            data = b"".join(c[2][3:] for c in chain)
            whole = b"".join(c[2] for c in chain)
            if chain[-1][1] == card["terminal_crc32"] and card["archive_sha256"] in (sha256(data), sha256(whole)):
                found.append(data)
            return
        for b in blocks:
            if b[0] == parent and b[2][:3] == b"%02d|" % i:
                walk(i + 1, b[1] & 255, chain + [b])

    walk(0, 0, [])
    return only(found).decode()


# ---------------------------------------------------------------- stage 7
def bit_planes(files):
    card, planes = load(files, "card.json"), []
    for i in range(8):
        raw = files[f"planes/{i}.rle"]
        planes.append([v for v, n in struct.iter_unpack("<BI", raw) for _ in range(n)])
    data = bytearray(card["size"])
    for d in range(8):
        src, inv = max(itertools.product(range(8), (0, 1)),
                       key=lambda m: sum((x >> m[0] & 1) ^ m[1] == y >> d & 1 for x, y in card["samples"]))
        for i, bit in enumerate(planes[d]):
            data[i] |= (bit ^ inv) << src
    assert sha256(data) == card["archive_sha256"]
    return data[256:304].decode()


def lane_permutation(files):
    obs = load(files, "observations.json")
    rows = next(v for k, v in obs.items() if k != "probes" and isinstance(v, list))
    maps = [collections.Counter((s, x[s] ^ y[d]) for x, y in obs["probes"] for s in range(7)).most_common(1)[0][0]
            for d in range(7)]
    out = b""
    for r in rows:
        x = [None] * 7
        for d, (s, key) in enumerate(maps):
            if r[d] is not None and r[d] >= 0:
                x[s] = r[d] ^ key
        gap = only(i for i in range(7) if x[i] is None)
        x[gap] = functools.reduce(lambda a, b: a ^ (b or 0), x, 0)
        out += bytes(x[:6])
    return out.decode()


# ---------------------------------------------------------------- stage 8
def anchored_track(files):
    t = load(files, "tracks.json")
    frames = sorted((f["tick"], set(map(tuple, f["points"]))) for f in t["frames"])
    (t1, p1), (t2, p2) = frames[1:3]
    s1, s2 = t1 * (t1 - 1) // 2, t2 * (t2 - 1) // 2
    origin = tuple(t["anchored_position"])

    def axis(o, u, w):
        acc, rem = divmod(t1 * (w - o) - t2 * (u - o), t1 * s2 - t2 * s1)
        vel, rem2 = divmod(u - o - acc * s1, t1)
        return None if rem or rem2 else (vel, acc)

    hits = set()
    for q, r in itertools.product(p1, p2):
        ax, ay = axis(origin[0], q[0], r[0]), axis(origin[1], q[1], r[1])
        if ax and ay:
            path = tuple(tuple(o + v * k + a * (k * (k - 1) // 2) for o, (v, a) in zip(origin, (ax, ay)))
                         for k, _ in frames)
            if all(p in pts for p, (_, pts) in zip(path, frames)):
                hits.add((origin + (ax[0], ay[0], ax[1], ay[1]), path))
    params, path = only(hits)
    return ",".join(map(str, params)) + "|" + ";".join(f"{x},{y}" for x, y in path)


def parity_shards(files):
    card, stripes = load(files, "card.json"), collections.defaultdict(dict)
    for raw in folder(files, "shards/").values():
        if crc_ok(raw, len(raw) - 4):
            stripe, lane = struct.unpack(">HB", raw[:3])
            stripes[stripe][lane] = raw[3:-4]
    data = b""
    for s in sorted(stripes):
        lanes = stripes[s]
        for gap in set(range(7)) - lanes.keys():
            lanes[gap] = xor(*lanes.values())
        data += b"".join(lanes[i] for i in range(6))
    data = data[:card["size"]]
    assert sha256(data) == card["archive_sha256"]
    return data[256:304].decode()


# ---------------------------------------------------------------- stage 9
def twofold_inventory(files):
    v = load(files, "inventory.json")

    def group(c):
        items = [i for i in v["items"] if i["class"] == c]
        return [(sum(i["mass"] for i in s), sum(i["flux"] for i in s), tuple(i["id"] for i in s))
                for s in itertools.combinations(items, v["class_counts"][c])]

    def join(a, b):
        return [(p[0] + q[0], p[1] + q[1], p[2] + q[2]) for p in a for q in b]

    g = [group(c) for c in range(5)]
    left = collections.defaultdict(list)
    for m, f, ids in join(g[0], g[1]):
        left[m, f].append(ids)
    return ",".join(sorted(only(
        a + b for m, f, b in join(join(g[2], g[3]), g[4])
        for a in left.get((v["total_mass"] - m, v["total_flux"] - f), ()))))


def road_register(files):
    obs = load(files, "observations.json")
    edges = obs["constraints"]
    adj = collections.defaultdict(list)
    for a, b, d in edges:
        adj[a].append((b, d))
        adj[b].append((a, -d))
    rng = random.Random(1)
    for _ in range(200000):
        root = rng.choice(sorted(adj))
        pos, queue = {root: 0}, [root]
        while queue:
            a = queue.pop(rng.randrange(len(queue)))
            for b, d in rng.sample(adj[a], len(adj[a])):
                if b not in pos:
                    pos[b] = pos[a] + d
                    queue.append(b)
        if sum(pos[b] - pos[a] != d for a, b, d in edges) == 6:
            break
    order = sorted(pos, key=pos.get)
    return only(a for a in (",".join(order), ",".join(order[::-1])) if sha256(a.encode()) == obs["answer_sha256"])


# ---------------------------------------------------------------- stage 10
def translate(files):
    corpus = load(files, "parallel-corpus.json")
    tenses = {"ak": "past", "um": "present", "es": "future"}

    def parse(text):
        words = text.split()
        subj = only(w[2:] for w in words if w[:2] == "qu")
        obj = only(w[2:] for w in words if w[:2] == "za")
        verb = only(w for w in words if w[:2] not in ("qu", "za"))
        return subj, obj, verb[:-2], tenses[verb[-2:]]

    noun, verb = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for e in corpus["examples"]:
        s, o, v, _ = parse(e["utterance"])
        g = e["gloss"]
        for table, key, val in ((noun, s, (g[0], g[1])), (noun, o, (g[3], g[4])), (verb, v, (g[2],))):
            if val[0] != "?":
                table[key][val] += 1
    out = []
    for q in corpus["queries"]:
        s, o, v, tense = parse(q)
        top = [t[k].most_common(1)[0][0] for t, k in ((noun, s), (verb, v), (noun, o))]
        out.append("-".join(sum(top, ()) + (tense,)))
    return "|".join(out).lower()


def cyclic_export(files):
    obs, src = load(files, "observations.json"), {}
    for start, rot, cells in obs["records"]:
        for i, v in enumerate(cells[len(cells) - rot:] + cells[:len(cells) - rot]):
            assert src.setdefault((start + i) % 101, v) == v
    ans = ",".join(str(src[i]) for i in obs["indices"])
    assert sha256(ans.encode()) == obs["answer_sha256"]
    return ans


# ---------------------------------------------------------------- stage 11
def fragment_pool(files):
    obs = load(files, "observations.json")
    pool = collections.defaultdict(lambda: collections.defaultdict(set))
    for page in map(bytes.fromhex, obs["pages"]):
        if len(page) >= 10 and crc_ok(page, len(page) - 4, "<I"):
            ident, idx, count = struct.unpack("<IBB", page[:6])
            pool[ident, count][idx].add(page[6:-4])
    frames = {}
    for (_, count), d in pool.items():
        for combo in itertools.product(*(d.get(i, ()) for i in range(count))):
            f = b"".join(combo)
            if len(f) == 38 and crc_ok(f, 34, "<I") and hashlib.blake2s(f[:22], digest_size=12).digest() == f[22:34]:
                frames[f[22:34]] = (f[2:14], f[14:22])
    cur, out = bytes.fromhex(obs["terminal"]), []
    while cur != bytes(12):
        cur, payload = frames[cur]
        out.append(payload)
    ans = b"".join(reversed(out)).decode()
    assert sha256(ans.encode()) == obs["answer_sha256"]
    return ans


def seating(files):
    s = load(files, "seating.json")
    names, found = s["names"], []
    test = {"distance": lambda x, y, v: abs(x - y) == v, "before": lambda x, y, v: x < y,
            "parity": lambda x, y, v: abs(x - y) % 2 == v, "gap": lambda x, y, v: abs(x - y) >= v}

    def place(i, pos):
        if i == len(names):
            found.append(",".join(sorted(names, key=pos.get)))
            return
        for t in set(range(len(names))) - set(pos.values()):
            nxt = {**pos, names[i]: t}
            if all(test[c["kind"]](nxt[c["a"]], nxt[c["b"]], c["value"])
                   for c in s["constraints"] if c["a"] in nxt and c["b"] in nxt):
                place(i + 1, nxt)

    place(0, {})
    return only(found)


# ---------------------------------------------------------------- stage 12
def erasure_rows(files):
    obs = load(files, "observations.json")
    p, xs, rows = obs["p"], dict(obs["lane_calibration"]), collections.defaultdict(list)
    for stripe, lane, v in obs["packets"]:
        rows[stripe].append((xs[lane], v))
    out = b""
    for s in sorted(rows):
        pts = rows[s]
        coef = [r[0] for r in solve_mod([[pow(x, e, p) for e in range(6)] for x, _ in pts[:6]],
                                        [[v] for _, v in pts[:6]], p)]
        assert all(sum(c * pow(x, e, p) for e, c in enumerate(coef)) % p == v for x, v in pts)
        out += bytes(coef)
    assert sha256(out) == obs["answer_sha256"]
    return out.decode()


def mosaic(files):
    card = load(files, "mural-card.json")
    n, ids, edges = card["size"], [], []
    for name, raw in folder(files, "tiles/").items():
        img = np.frombuffer(raw[-24 * 24 * 3:], np.uint8).reshape(24, 24, 3).astype(int)
        for k in range(4):
            a = np.rot90(img, -k)
            ids.append((name[:-4], k))
            edges.append([a[0, 1:-1], a[1:-1, -1], a[-1, 1:-1][::-1], a[1:-1, 0][::-1]])
    edges = np.array(edges)
    fwd = edges.reshape(len(ids), 4, -1)
    rev = edges[:, :, ::-1].reshape(len(ids), 4, -1)
    dark = edges.max(axis=(2, 3)) <= 6

    def fits(side, other):
        return [set(np.flatnonzero(np.abs(fwd[i, side] - rev[:, other]).sum(1) <= card["threshold"]))
                for i in range(len(ids))]

    right, down, found = fits(1, 3), fits(2, 0), []

    def place(i, board, used):
        if i == n * n:
            found.append(",".join(f"{ids[j][0]}:{ids[j][1]}" for j in board))
            return
        r, c = divmod(i, n)
        cand = set(np.flatnonzero((dark == [r == 0, c == n - 1, r == n - 1, c == 0]).all(1)))
        if i == 0:
            cand = {j for j in cand if ids[j][0] == card["anchor"]}
        if c:
            cand &= right[board[-1]]
        if r:
            cand &= down[board[i - n]]
        for j in cand:
            if ids[j][0] not in used:
                place(i + 1, board + [j], used | {ids[j][0]})

    place(0, [], frozenset())
    return only(found)


# ---------------------------------------------------------------- stage 13
def drift_register(files):
    s, cal, fit = load(files, "clock-register.json"), collections.defaultdict(list), {}
    for c in s["calibration"]:
        cal[c["device"]].append((c["reference"], c["raw"]))
    lo, hi = s["step_period_bounds"]
    for dev, pts in cal.items():
        votes = collections.Counter((g, r - g * t - t // p, p) for g in s["gain_options"]
                                    for p in range(lo, hi + 1) for t, r in pts)
        fit[dev], score = votes.most_common(1)[0]
        assert score == len(pts) - s["bad_per_device"]
    times = {}
    for e in s["events"]:
        g, b, p = fit[e["device"]]
        guess = (e["raw"] - b) * p // (g * p + 1)
        times[e["id"]] = only(t for t in range(guess - 3, guess + 4) if g * t + b + t // p == e["raw"])
    return ",".join(sorted(times, key=times.get)) + "|" + ";".join(
        f"{d}:{g},{b},{p}" for d, (g, b, p) in sorted(fit.items()))


def delta_log(files):
    obs, rows, out = load(files, "observations.json"), collections.defaultdict(list), b""
    for seq, *rest in obs["rows"]:
        rows[seq].append(rest)
    for seq in sorted(rows):
        hits = set()
        for key, start, crc in {(k, s, c) for k, s, _, c in rows[seq]}:
            for stored in itertools.product(*({r[2][i] for r in rows[seq]} for i in range(8))):
                prev, plain = start, bytearray()
                for v in stored:
                    prev ^= v ^ key
                    plain.append(prev)
                if zlib.crc32(plain) == crc:
                    hits.add(bytes(plain))
        out += only(hits)
    assert sha256(out) == obs["answer_sha256"]
    return out.decode()


# ---------------------------------------------------------------- stage 14
def circular_bloom(files):
    s, bridges = load(files, "short-reads.json"), load(files, "paired-reads.json")["bridges"]
    k, size = s["k"], s["length"]
    comp = str.maketrans("ACGT", "TGCA")

    def rc(x):
        return x[::-1].translate(comp)

    def canon(x):
        return min(x, rc(x))

    left = {x: int(n / s["nominal_depth"] + 0.5) for x, n in collections.Counter(map(canon, s["reads"])).items()}
    assert sum(left.values()) == size

    def bridged(ring):
        text = ring + ring
        starts = collections.defaultdict(list)
        for i in range(size):
            starts[text[i:i + k]].append(i)
        return all(any(text[(i + b["start_distance"]) % size:][:k] == r
                       for l, r in ((b["left"], b["right"]), (rc(b["right"]), rc(b["left"])))
                       for i in starts.get(l, ())) for b in bridges)

    seq, found = list(s["anchor"]), set()
    left[canon(s["anchor"])] -= 1
    stack = [iter("ACGT")]
    while stack:
        for ch in stack[-1]:
            c = canon("".join(seq[1 - k:]) + ch)
            if left.get(c, 0) < 1:
                continue
            if len(seq) == size + k - 2:
                walk = "".join(seq) + ch
                if walk[size:] == walk[:k - 1] and bridged(walk[:size]):
                    found.add(walk[:size])
                continue
            left[c] -= 1
            seq.append(ch)
            stack.append(iter("ACGT"))
            break
        else:
            stack.pop()
            if stack:
                left[canon("".join(seq[-k:]))] += 1
                seq.pop()
    return only(found)


def threefold_budget(files):
    v = load(files, "budgets.json")
    items = sorted(v["items"], key=lambda i: i["id"])

    def optimum(fixed):
        model = cp_model.CpModel()
        x = [model.NewBoolVar(i["id"]) for i in items]
        for j, f in enumerate(fixed):
            model.Add(x[j] == f)
        for d, cap in enumerate(v["budgets"]):
            model.Add(sum(a * i["costs"][d] for a, i in zip(x, items)) <= cap)
        model.Maximize(sum(a * i["value"] for a, i in zip(x, items)))
        solver = cp_model.CpSolver()
        return round(solver.ObjectiveValue()) if solver.Solve(model) == cp_model.OPTIMAL else -1

    best, fixed = optimum([]), []
    for _ in items:
        fixed.append(1 if optimum(fixed + [1]) == best else 0)
    return f"{best}|" + ",".join(i["id"] for i, f in zip(items, fixed) if f)


# ---------------------------------------------------------------- stage 15
def lexicon(files):
    book, text = load(files, "compound-lexicon.json"), load(files, "long-inscription.json")
    examples = [(e["gloss"], e["encoded"]) for e in book["examples"]]

    def clash(a, b):
        return a.startswith(b) or b.startswith(a)

    def legal(gloss, cut):
        return all(cut[i] == cut[j] if gloss[i] == gloss[j] else not clash(cut[i], cut[j])
                   for i, j in ((0, 1), (0, 2), (1, 2)))

    cuts = []
    for g, e in examples:
        raw = [(e[:a], e[a:a + b], e[a + b:]) for a in (2, 3, 4) for b in (2, 3, 4) if 2 <= len(e) - a - b <= 4]
        cuts.append([c for c in raw if legal(g, c)])
    changed = True
    while changed:
        words = {}
        for (g, _), cs in zip(examples, cuts):
            for i, sym in enumerate(g):
                opts = {c[i] for c in cs}
                words[sym] = words.get(sym, opts) & opts
        known = {s: next(iter(w)) for s, w in words.items() if len(w) == 1}
        for sym in words:
            words[sym] = {w for w in words[sym] if not any(o != sym and clash(w, k) for o, k in known.items())}
        trimmed = [[c for c in cs if all(c[i] in words[g[i]] for i in range(3))]
                   for (g, _), cs in zip(examples, cuts)]
        changed, cuts = trimmed != cuts, trimmed
    words = {s: only(w) for s, w in words.items()}
    back, out, buf = {w: s for s, w in words.items()}, "", ""
    for ch in text["encoded"]:
        buf += ch
        if buf in back:
            out, buf = out + back[buf], ""
    assert not buf and len(out) == text["symbol_count"] and zlib.crc32(out.encode()) == text["crc32"]
    return out + "|" + ",".join(words[s] for s in book["symbols"])


def stripe_morgue(files):
    card, groups = load(files, "rack-card.json"), collections.defaultdict(list)
    p, k, cols = card["field"], card["degree"] + 1, card["value_columns"]
    for name, raw in folder(files, "shards/").items():
        groups[raw[:10]].append((raw[10], struct.unpack(f">{cols}H", raw[11:]), name[:-4]))
    chunks, bad = {}, []
    for shards in groups.values():
        for sub in itertools.combinations(shards, k):
            coef = solve_mod([[pow(x, e, p) for e in range(k)] for x, _, _ in sub], [y for _, y, _ in sub], p)
            wrong = [name for x, y, name in shards
                     if any(sum(coef[e][j] * pow(x, e, p) for e in range(k)) % p != y[j] for j in range(cols))]
            if len(wrong) == card["corrupt_per_group"]:
                break
        bad += wrong
        frame = bytes(v for row in coef for v in row)
        assert crc_ok(frame, 2 + frame[1])
        chunks[frame[0]] = frame[2:2 + frame[1]].decode()
    return "".join(chunks[i] for i in sorted(chunks)) + "|" + ",".join(sorted(bad))


# ---------------------------------------------------------------- stage 16
def affine_transport(files):
    card = load(files, "card.json")
    pairs = card["calibration"]
    mul, bias = max(itertools.product(range(1, 256, 2), range(256)),
                    key=lambda m: sum((m[0] * x + m[1]) % 256 == y for x, y in pairs))
    inv, prev, out = pow(mul, -1, 256), card["initial_feedback"], bytearray()
    for c in files["capture.bin"]:
        out.append((c - bias) * inv % 256 ^ prev)
        prev = c
    assert sha256(out) == card["archive_sha256"]
    return out[256:304].decode()


def differential_stream(files):
    card, frames = load(files, "card.json"), {}
    for raw in folder(files, "blocks/").values():
        seq, parent, size, crc = struct.unpack(">HIHI", raw[:12])
        key, prev, plain = (parent ^ seq * 41) & 255, 0, bytearray()
        for b in raw[12:]:
            prev ^= b ^ key
            plain.append(prev)
        if len(plain) == size and zlib.crc32(plain) == crc:
            frames[seq, parent] = (crc, plain)
    seq = crc = 0
    data = b""
    while (seq, crc) in frames:
        crc, plain = frames[seq, crc]
        data += plain
        seq += 1
    assert crc == card["terminal_crc"] and sha256(data) == card["archive_sha256"]
    return data[256:304].decode()


STAGES = [
    (carve_image, split_ledger),
    (crew_schedule, broken_directory),
    (match_registers, repair_inscriptions),
    (job_shop, quadratic_clocks),
    (permuted_base32, film_scan),
    (chronology, woven_archive),
    (bit_planes, lane_permutation),
    (anchored_track, parity_shards),
    (twofold_inventory, road_register),
    (translate, cyclic_export),
    (fragment_pool, seating),
    (erasure_rows, mosaic),
    (drift_register, delta_log),
    (circular_bloom, threefold_budget),
    (lexicon, stripe_morgue),
    (affine_transport, differential_stream),
]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else only(glob.glob("*FEDRA_Blackout_Logs.img"))
    with open(path, "rb") as fh:
        archive = rebuild_store(fh.read())
    print("[1] archive rebuilt:", len(archive), "bytes")
    answer = walk_dispatch(archive)
    print("[2] dispatch token :", answer)
    sealed = collect_stages(archive)
    for seq, solvers in enumerate(STAGES, 1):
        records = unpack(unseal(sealed[seq], seq, answer))
        answer = "\n".join(solve(files) for solve, files in zip(solvers, records, strict=True))
        print(f"[3] stage {seq:02d} solved")
    print("[+] FLAG:", unseal(sealed[len(STAGES) + 1], len(STAGES) + 1, answer).decode())


if __name__ == "__main__":
    main()
