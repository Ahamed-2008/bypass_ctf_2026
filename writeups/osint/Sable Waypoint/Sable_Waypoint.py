#!/usr/bin/env python3
import sys, struct, json, hashlib, zlib, re, os, base64, math, io, wave, random, itertools
from collections import Counter, defaultdict
import numpy as np
from PIL import Image
from bs4 import BeautifulSoup
from scipy.optimize import milp, LinearConstraint, Bounds
from sympy.ntheory.modular import crt
from sympy.ntheory.residue_ntheory import sqrt_mod

# 5x7 glyph bitmap templates for Base32 characters (32 glyphs)
GLYPH_MAP_SORTED = [
    'J', '4', '6', '2', 'C', 'G', 'O', 'Q',
    'A', 'S', 'L', 'Y', 'X', 'V', 'U', 'W',
    'H', 'K', 'N', 'M', '3', 'D', 'P', 'B',
    'R', '7', 'Z', 'T', 'I', '5', 'F', 'E',
]
NUM_MAP_SORTED = [14, 11, 16, 12, 10, 13, 15, 4, 1, 6, 2, 8, 9, 3, 7, 5]

def load_png_chunks(path):
    data = open(path, 'rb').read()
    pos = 8
    texts, astr = {}, {}
    while pos < len(data):
        length = struct.unpack('>I', data[pos:pos+4])[0]
        ctype = data[pos+4:pos+8]
        cdata = data[pos+8:pos+8+length]
        if ctype == b'tEXt':
            k, v = cdata.split(b'\x00', 1)
            texts[k.decode()] = json.loads(v.decode())
        elif ctype == b'aSTr':
            seq = struct.unpack('>I', cdata[:4])[0]
            astr[seq] = cdata[4:]
        pos += 12 + length
        if ctype == b'IEND':
            break
    return texts, astr

def recover_initial_dispatch(path, field_rec):
    arr = np.array(Image.open(path))
    ax, ay, acell, asize = field_rec['atlas']
    atlas_cells = arr[ay:ay+acell*asize, ax:ax+acell*asize].reshape(asize, acell, asize, acell, 3).transpose(0, 2, 1, 3, 4)
    atlas_colors = atlas_cells[:, :, 0, 0, :].astype(int)

    # Decode 96x96 Base32 characters via exact 5x7 ink bitmaps
    ink_bits = np.any(atlas_cells[:, :, 1:8, 2:7, :] != atlas_cells[:, :, 0:1, 0:1, :], axis=4).reshape(asize * asize, 35)
    _, inv = np.unique(ink_bits, axis=0, return_inverse=True)
    atlas_chars = np.array([GLYPH_MAP_SORTED[i] for i in inv]).reshape(asize, asize)

    # Match all 6 plates across 8 dihedral orientations (allowing 3 perturbed terrain tiles per plate)
    plate_cands = []
    plate_dark = []
    for pidx, (px, py, pcell, psize) in enumerate(field_rec['plates']):
        p = arr[py:py+pcell*psize, px:px+pcell*psize].reshape(psize, pcell, psize, pcell, 3).transpose(0, 2, 1, 3, 4)
        pcol = p[:, :, 0, 0, :].astype(int)
        # Collect numbered cells (dark ink inside 25x25 tile)
        pg = p.mean(axis=4)
        for r in range(psize):
            for c in range(psize):
                if pg[r, c, 5:20, 5:20].min() < 100:
                    plate_dark.append((pidx, r, c, (pg[r, c, 7:14, 6:17] < 120).reshape(-1)))

        cands = []
        for flip in (False, True):
            g = np.fliplr(pcol) if flip else pcol
            for k in range(4):
                og = np.rot90(g, k)
                for r0 in range(asize - psize + 1):
                    for c0 in range(asize - psize + 1):
                        mism = int(np.any(atlas_colors[r0:r0+psize, c0:c0+psize] != og, axis=2).sum())
                        if mism <= 5:
                            cands.append((r0, c0, flip, k))
        plate_cands.append(cands)

    # Disambiguate true plate positions using pairwise squared distances (range2) with faults=1
    range2 = field_rec['range2']
    faults = field_rec['faults']
    chosen = None
    for combo in itertools.product(*plate_cands):
        bad = 0
        for u, v, d2_exp in range2:
            d2 = (combo[u][0] - combo[v][0]) ** 2 + (combo[u][1] - combo[v][1]) ** 2
            if d2 != d2_exp:
                bad += 1
                if bad > faults:
                    break
        if bad == faults:
            chosen = combo
            break
    assert chosen is not None, 'Failed to disambiguate plate positions'

    # Decode 2-digit waypoint labels (01..16) across all 6 plates
    flat_sub = np.array([x[3] for x in plate_dark])
    _, inv2 = np.unique(flat_sub, axis=0, return_inverse=True)
    plate_nums = [np.zeros((11, 11), dtype=int) for _ in range(len(field_rec['plates']))]
    for (pidx, r, c, _), pat_idx in zip(plate_dark, inv2):
        plate_nums[pidx][r, c] = NUM_MAP_SORTED[pat_idx]

    b32_parts = []
    for pidx, (r0, c0, flip, k) in enumerate(chosen):
        grid = plate_nums[pidx]
        og = np.rot90(np.fliplr(grid) if flip else grid, k)
        chars = {}
        for dr in range(og.shape[0]):
            for dc in range(og.shape[1]):
                if og[dr, dc] > 0:
                    chars[og[dr, dc]] = atlas_chars[r0 + dr, c0 + dc]
        b32_parts.append(''.join(chars[i] for i in sorted(chars)))
    b32_s = ''.join(b32_parts)
    b32_s += '=' * ((8 - len(b32_s) % 8) % 8)
    return base64.b32decode(b32_s).decode('ascii')

def decrypt_stage(astr, domain, seq, prev_str):
    ct = astr[seq]
    ks = hashlib.shake_256(domain.encode('ascii') + struct.pack('>I', seq) + prev_str.encode('utf-8')).digest(len(ct))
    pt = bytes(a ^ b for a, b in zip(ct, ks))
    return zlib.decompress(pt).decode('utf-8')

def parse_bulletin(html):
    soup = BeautifulSoup(html, 'html.parser')
    articles = []
    for art in soup.find_all('article'):
        h2 = art.find('h2').text if art.find('h2') else ''
        pre = art.find('pre').text if art.find('pre') else ''
        scripts = []
        for sc in art.find_all('script', type='application/json'):
            scripts.extend(json.loads(sc.text))
        articles.append({'title': h2, 'prompt': pre, 'attachments': scripts})
    return articles

# ================= SOLVERS =================

def solve_cipher_cages(article):
    data = article['attachments'][0]['json']
    n = data['size']
    nvars = n * n * n
    def idx(r, c, d):
        return (r * n + c) * n + d
    rows_A, lb, ub = [], [], []
    def add_eq(terms, rhs):
        row = np.zeros(nvars)
        for v, coef in terms:
            row[v] = coef
        rows_A.append(row); lb.append(rhs); ub.append(rhs)
    for r in range(n):
        for c in range(n):
            add_eq([(idx(r, c, d), 1) for d in range(n)], 1)
    for r in range(n):
        for d in range(n):
            add_eq([(idx(r, c, d), 1) for c in range(n)], 1)
    for c in range(n):
        for d in range(n):
            add_eq([(idx(r, c, d), 1) for r in range(n)], 1)
    for cage in data['cages']:
        terms = []
        for cell in cage['cells']:
            r, c = divmod(cell, n)
            for d in range(n):
                terms.append((idx(r, c, d), d + 1))
        add_eq(terms, cage['sum'])
    for cell, val in data['givens']:
        r, c = divmod(cell, n)
        add_eq([(idx(r, c, val - 1), 1)], 1)
    A = np.array(rows_A)
    res = milp(c=np.zeros(nvars), integrality=np.ones(nvars), bounds=Bounds(0, 1), constraints=LinearConstraint(A, lb, ub))
    assert res.success, f"MILP failed: {res.message}"
    x = np.round(res.x).astype(int).reshape(n, n, n)
    return ''.join(str(int(np.argmax(x[r, c])) + 1) for r in range(n) for c in range(n))

def solve_split_codeword(article):
    data = article['attachments'][0]['json']
    prompt = article['prompt']
    p = data['p']
    obs = data['observations']
    target_sha = data.get('answer_sha256')
    word_to_num = {'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12,'thirteen':13,'fourteen':14,'fifteen':15}
    m_deg = re.search(r'degree[- ]([a-z]+|\d+)', prompt.lower())
    deg = int(m_deg.group(1)) if m_deg.group(1).isdigit() else word_to_num[m_deg.group(1)]
    m_err = re.search(r'([a-z]+|\d+)\s+sample residues are false', prompt.lower())
    e = int(m_err.group(1)) if m_err.group(1).isdigit() else word_to_num[m_err.group(1)]

    n_q = deg + e
    n_e = e
    M, rhs = [], []
    for x, y in obs:
        row = [pow(x, i, p) for i in range(n_q)] + [(-y * pow(x, j, p)) % p for j in range(n_e)]
        b = (y * pow(x, e, p) - pow(x, deg + e, p)) % p
        M.append(row); rhs.append(b)

    m, n = len(M), len(M[0])
    aug = [M[i][:] + [rhs[i]] for i in range(m)]
    row = 0
    pivots = []
    for col in range(n):
        piv = next((r for r in range(row, m) if aug[r][col] % p != 0), None)
        if piv is None: continue
        aug[row], aug[piv] = aug[piv], aug[row]
        inv = pow(aug[row][col], -1, p)
        aug[row] = [(v * inv) % p for v in aug[row]]
        for r in range(m):
            if r != row and aug[r][col] != 0:
                fac = aug[r][col]
                aug[r] = [(aug[r][c] - fac * aug[row][c]) % p for c in range(n + 1)]
        pivots.append(col); row += 1
    sol = [0] * n
    for r, col in enumerate(pivots):
        sol[col] = aug[r][n]

    Q = sol[:n_q] + [1]
    E = sol[n_q:] + [1]
    Qd, Ed = Q[::-1], E[::-1]
    fd, rem = [], Qd[:]
    for i in range(len(Qd) - len(Ed) + 1):
        coef = rem[i] % p
        fd.append(coef)
        for j in range(len(Ed)):
            rem[i + j] = (rem[i + j] - coef * Ed[j]) % p
    assert all(r % p == 0 for r in rem)
    f = fd[::-1]
    roots = [x for x in range(p) if sum(c * pow(x, i, p) for i, c in enumerate(f)) % p == 0]
    ans = ','.join(map(str, sorted(roots)))
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_drift_register(article):
    data = article['attachments'][0]['json']
    gains = data['gain_options']
    b_lo, b_hi = data['bias_bounds']
    p_lo, p_hi = data['step_period_bounds']
    bad_n = data['bad_per_device']

    by_dev = defaultdict(list)
    for row in data['calibration']:
        by_dev[row['device']].append((row['reference'], row['raw']))

    params = {}
    for dev in sorted(by_dev):
        pts = by_dev[dev]
        expected_good = len(pts) - bad_n
        found = []
        for g in gains:
            for per in range(p_lo, p_hi + 1):
                biases = [raw - g * t - (t // per) for t, raw in pts]
                bc, cnt = Counter(biases).most_common(1)[0]
                if cnt >= expected_good and b_lo <= bc <= b_hi:
                    found.append((g, bc, per, cnt))
        assert len(found) == 1, f"Device {dev}: {found}"
        g, b, per, _ = found[0]
        params[dev] = (g, b, per)

    ev_times = []
    for ev in data['events']:
        dev = ev['device']
        raw = ev['raw']
        g, b, per = params[dev]
        # Binary search t such that g*t + b + t//per == raw
        lo, hi = -10**9, 10**9
        while lo <= hi:
            mid = (lo + hi) // 2
            val = g * mid + b + (mid // per)
            if val == raw:
                ev_times.append((mid, ev['id']))
                break
            elif val < raw:
                lo = mid + 1
            else:
                hi = mid - 1
        else:
            raise ValueError(f"Could not invert event {ev}")

    ev_times.sort()
    ev_str = ','.join(eid for _, eid in ev_times)
    cal_str = ';'.join(f"{dev}:{params[dev][0]},{params[dev][1]},{params[dev][2]}" for dev in sorted(params))
    return f"{ev_str}|{cal_str}"

def solve_interference_spectrum(article):
    data = article['attachments'][0]['json']
    costs = data['costs']
    edges = data['edges']
    n = len(costs)
    k = len(costs[0])
    nvars = n * k
    def idx(v, c): return v * k + c

    rows_A, lb, ub = [], [], []
    # Each vertex gets exactly 1 channel
    for v in range(n):
        row = np.zeros(nvars)
        for c in range(k): row[idx(v, c)] = 1
        rows_A.append(row); lb.append(1); ub.append(1)
    # Edges cannot share channel
    for u, v in edges:
        for c in range(k):
            row = np.zeros(nvars)
            row[idx(u, c)] = 1; row[idx(v, c)] = 1
            rows_A.append(row); lb.append(0); ub.append(1)

    c_vec = np.array([costs[v][c] for v in range(n) for c in range(k)], dtype=float)
    A = np.array(rows_A)
    res = milp(c=c_vec, integrality=np.ones(nvars), bounds=Bounds(0, 1), constraints=LinearConstraint(A, lb, ub))
    assert res.success
    opt_cost = int(round(res.fun))

    # Add cost == opt_cost constraint and find lexicographically smallest vector
    rows_A.append(c_vec); lb.append(opt_cost); ub.append(opt_cost)
    chosen = []
    for v in range(n):
        # minimize channel of vertex v
        obj = np.zeros(nvars)
        for c in range(k): obj[idx(v, c)] = c
        res = milp(c=obj, integrality=np.ones(nvars), bounds=Bounds(0, 1), constraints=LinearConstraint(np.array(rows_A), lb, ub))
        assert res.success
        cv = int(round(res.fun))
        chosen.append(cv)
        row = np.zeros(nvars); row[idx(v, cv)] = 1
        rows_A.append(row); lb.append(1); ub.append(1)

    return f"{opt_cost}|{''.join(map(str, chosen))}"

def solve_residue_mirror(article):
    data = article['attachments'][0]['json']
    target_sha = data.get('answer_sha256')
    primes, choices = [], []
    for p, s, prod, a, b, qtag, ctag in data['rows']:
        # v^2 - s*v + prod = 0 mod p
        disc = (s * s - 4 * prod) % p
        sq = sqrt_mod(disc, p, all_roots=True) or []
        inv2 = pow(2, -1, p)
        roots = sorted(set(((s + r) * inv2) % p for r in sq))
        valid = [v for v in roots if (a * v * v + b * v) % p == qtag and (v * v * v + 3 * v + 5) % p == ctag]
        if not valid:
            valid = [v for v in roots if (a * v * v + b * v) % p == qtag or (v * v * v + 3 * v + 5) % p == ctag]
        if not valid:
            valid = roots
        primes.append(p)
        choices.append(valid)

    # Cartesian product over any ambiguous rows (usually all len 1)
    import itertools
    for vals in itertools.product(*choices):
        x, mod = crt(primes, list(vals))
        ans = str(int(x))
        if not target_sha or hashlib.sha256(ans.encode()).hexdigest() == target_sha:
            return ans
    raise ValueError("Residue Mirror failed")

def solve_lane_permutation(article):
    card = None
    lanes = {}
    for att in article['attachments']:
        if att['name'].endswith('.json'):
            card = att['json']
        elif att['name'].startswith('lanes/'):
            idx = int(att['name'].split('/')[1].split('.')[0])
            lanes[idx] = base64.b64decode(att['base64'])
    w = card['width']
    size = card['size']
    faults = card['faults']
    cals = [(bytes.fromhex(a), bytes.fromhex(b)) for a, b in card['calibration']]
    min_good = len(cals) - faults

    mapping = {} # emit_col -> (orig_col, mask)
    for j in range(w):
        best = []
        for src in range(w):
            xors = [o[src] ^ e[j] for o, e in cals]
            mask, cnt = Counter(xors).most_common(1)[0]
            if cnt >= min_good:
                best.append((cnt, src, mask))
        best.sort(reverse=True)
        assert best, f"No match for lane {j}"
        _, src, mask = best[0]
        mapping[j] = (src, mask)

    nwords = len(lanes[0])
    out = bytearray(nwords * w)
    for j in range(w):
        src, mask = mapping[j]
        col = lanes[j]
        for i in range(nwords):
            out[i * w + src] = col[i] ^ mask
    stream = bytes(out[:size])
    if 'archive_sha256' in card:
        assert hashlib.sha256(stream).hexdigest() == card['archive_sha256']
    m = re.search(r'(\d+)\s+ASCII bytes at zero-based offset\s+(\d+)', article['prompt'])
    length, offset = int(m.group(1)), int(m.group(2))
    return stream[offset:offset+length].decode('ascii')

def solve_spectrum_card(article):
    card, train_wav, rec_wav = None, None, None
    for att in article['attachments']:
        if att['name'].endswith('.json'):
            card = att['json']
        elif 'training' in att['name']:
            train_wav = base64.b64decode(att['base64'])
        elif att['name'].endswith('.wav'):
            rec_wav = base64.b64decode(att['base64'])

    def load_wav(raw):
        with wave.open(io.BytesIO(raw), 'rb') as wf:
            sr = wf.getframerate()
            sig = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(float)
        return sr, sig

    sr, tsig = load_wav(train_wav)
    sr2, rsig = load_wav(rec_wav)
    assert sr == sr2

    tsym = card['training_symbols']
    n_train = len(tsym)
    d_train = len(tsig) / n_train
    factor = d_train / card['nominal_training_samples']
    cand_nom = card['nominal_frequency_candidates']
    cand_act = [f / factor for f in cand_nom]

    def detect_pair(seg):
        n = len(seg)
        t = np.arange(n) / sr
        w = np.hanning(n)
        sw = seg * w
        mags = []
        for f_act in cand_act:
            c = np.exp(-2j * np.pi * f_act * t)
            mags.append(abs(np.dot(sw, c)))
        top2 = np.argsort(mags)[-2:]
        pair = tuple(sorted([cand_nom[top2[0]], cand_nom[top2[1]]]))
        return pair

    sym_to_pair = {}
    pair_to_sym = {}
    for i, ch in enumerate(tsym):
        s0 = int(round(i * d_train))
        s1 = int(round((i + 1) * d_train))
        pair = detect_pair(tsig[s0:s1])
        sym_to_pair[ch] = pair
        pair_to_sym[pair] = ch
    assert len(pair_to_sym) == len(tsym), f"Duplicate tone pairs! {len(pair_to_sym)}"

    # Decode recording.wav: find active region and best (start, delta, order)
    sync = card['sync']
    n_payload = card['payload_symbols']
    n_total = len(sync) + n_payload + 7
    nz = np.where(np.abs(rsig) > 10)[0]
    first_nz, last_nz = int(nz[0]), int(nz[-1])
    active_len = last_nz - first_nz + 1

    best_decode = None
    d_base = int(round(d_train))
    # Try both (short, long) and (long, short) patterns, with d0=d_base or d0=d_base-delta/2
    for delta in card['actual_duration_delta_candidates']:
        for d_even, d_odd in [(d_base, d_base + delta), (d_base + delta, d_base), (d_base - delta, d_base), (d_base, d_base - delta)]:
            n_even = (n_total + 1) // 2
            n_odd = n_total // 2
            exp_len = n_even * d_even + n_odd * d_odd
            if abs(exp_len - active_len) <= 10:
                # Try start near first_nz
                for start in [first_nz, max(0, first_nz - 1), first_nz + 1]:
                    if not (card['start_interval'][0] <= start <= card['start_interval'][1]):
                        continue
                    pos = start
                    syms = []
                    ok = True
                    for i in range(n_total):
                        d = d_even if i % 2 == 0 else d_odd
                        seg = rsig[pos:pos+d]
                        if len(seg) < d:
                            ok = False; break
                        pair = detect_pair(seg)
                        if pair not in pair_to_sym:
                            ok = False; break
                        syms.append(pair_to_sym[pair])
                        pos += d
                    if ok and ''.join(syms[:len(sync)]) == sync:
                        best_decode = ''.join(syms)
                        break
            if best_decode:
                break
        if best_decode:
            break
    assert best_decode, f"Could not decode recording.wav (active_len={active_len}, d_base={d_base})"
    payload = best_decode[len(sync):len(sync)+n_payload]
    # Verify CRC if needed (already verified by next stage zlib!)
    pairs_str = ','.join(f"{sym_to_pair[ch][0]}/{sym_to_pair[ch][1]}" for ch in card['alphabet'])
    return f"{payload}|{pairs_str}"

def solve_threefold_budget(article):
    data = article['attachments'][0]['json']
    items = sorted(data['items'], key=lambda x: x['id'])
    budgets = data['budgets']
    n = len(items)
    d = len(budgets)

    A = np.array([[items[i]['costs'][j] for i in range(n)] for j in range(d)], dtype=float)
    ub = np.array(budgets, dtype=float)
    lb = np.zeros(d)
    vals = np.array([items[i]['value'] for i in range(n)], dtype=float)

    res = milp(c=-vals, integrality=np.ones(n), bounds=Bounds(0, 1), constraints=LinearConstraint(A, lb, ub))
    assert res.success
    opt_val = int(round(-res.fun))

    # Lexicographically smallest sorted selected-ID list: since all values > 0, no optimal subset is a prefix of another,
    # so greedily maximizing x[0], x[1], ..., x[n-1] gives the exact lex-smallest sorted ID list!
    rows_A = list(A) + [vals]
    lbs = list(lb) + [opt_val]
    ubs = list(ub) + [opt_val]
    chosen = []
    for i in range(n):
        obj = np.zeros(n); obj[i] = -1.0
        r = milp(c=obj, integrality=np.ones(n), bounds=Bounds(0, 1), constraints=LinearConstraint(np.array(rows_A), lbs, ubs))
        assert r.success
        xi = int(round(-r.fun))
        if xi == 1:
            chosen.append(items[i]['id'])
        row = np.zeros(n); row[i] = 1.0
        rows_A.append(row); lbs.append(xi); ubs.append(xi)

    return f"{opt_val}|{','.join(chosen)}"

def solve_unglossed_register(article):
    lex, ins = None, None
    for att in article['attachments']:
        if 'lexicon' in att['name']:
            lex = att['json']
        else:
            ins = att['json']
    syms = lex['symbols']
    min_l, max_l = lex['minimum_lexeme_length'], lex['maximum_lexeme_length']
    examples = [(e['gloss'], e['encoded']) for e in lex['examples']]

    # Candidate sets per symbol from start/end positions and middle positions
    cands = {s: None for s in syms}
    for g, enc in examples:
        s0, s1, s2 = g[0], g[1], g[2]
        p0 = {enc[:l] for l in range(min_l, min(max_l, len(enc) - 2*min_l) + 1)}
        cands[s0] = p0 if cands[s0] is None else (cands[s0] & p0)
        p2 = {enc[-l:] for l in range(min_l, min(max_l, len(enc) - 2*min_l) + 1)}
        cands[s2] = p2 if cands[s2] is None else (cands[s2] & p2)
        p1 = set()
        for l0 in range(min_l, max_l + 1):
            for l2 in range(min_l, max_l + 1):
                l1 = len(enc) - l0 - l2
                if min_l <= l1 <= max_l:
                    p1.add(enc[l0:len(enc)-l2])
        cands[s1] = p1 if cands[s1] is None else (cands[s1] & p1)

    # Iterative constraint propagation
    changed = True
    while changed:
        changed = False
        # Prune using examples
        for g, enc in examples:
            s0, s1, s2 = g[0], g[1], g[2]
            v0, v1, v2 = set(), set(), set()
            for c0 in cands[s0]:
                if not enc.startswith(c0): continue
                rem = enc[len(c0):]
                for c2 in cands[s2]:
                    if not rem.endswith(c2): continue
                    mid = rem[:len(rem)-len(c2)]
                    if mid in cands[s1]:
                        v0.add(c0); v1.add(mid); v2.add(c2)
            for s, vs in [(s0, v0), (s1, v1), (s2, v2)]:
                if len(vs) < len(cands[s]):
                    cands[s] = vs
                    changed = True
        # Prefix-free pruning against fixed symbols
        fixed = {s: next(iter(cs)) for s, cs in cands.items() if len(cs) == 1}
        for s, cs in list(cands.items()):
            if len(cs) > 1:
                new_cs = {w for w in cs if not any((w.startswith(fw) or fw.startswith(w)) for fs, fw in fixed.items() if fs != s)}
                if len(new_cs) < len(cs):
                    cands[s] = new_cs
                    changed = True

    # Backtrack if any symbol still has >1 candidate
    assignment = {s: next(iter(cs)) for s, cs in cands.items() if len(cs) == 1}
    if len(assignment) < len(syms):
        rem_syms = sorted([s for s in syms if s not in assignment], key=lambda s: len(cands[s]))
        def bt(idx):
            if idx == len(rem_syms):
                return all(assignment[g[0]] + assignment[g[1]] + assignment[g[2]] == enc for g, enc in examples)
            s = rem_syms[idx]
            for w in cands[s]:
                if any(w.startswith(fw) or fw.startswith(w) for fw in assignment.values()):
                    continue
                assignment[s] = w
                ok = True
                for g, enc in examples:
                    if g[0] in assignment and g[1] in assignment and g[2] in assignment:
                        if assignment[g[0]] + assignment[g[1]] + assignment[g[2]] != enc:
                            ok = False; break
                if ok and bt(idx + 1):
                    return True
                del assignment[s]
            return False
        assert bt(0), "Unglossed Register backtracking failed"

    # Decode long inscription
    inv = {w: s for s, w in assignment.items()}
    enc_long = ins['encoded']
    pos = 0
    decoded = []
    while pos < len(enc_long):
        matched = False
        for l in range(min_l, max_l + 1):
            w = enc_long[pos:pos+l]
            if w in inv:
                decoded.append(inv[w])
                pos += l
                matched = True
                break
        assert matched, f"Failed to decode long inscription at pos {pos}"
    msg = ''.join(decoded)
    assert len(msg) == ins['symbol_count'], f"Count mismatch {len(msg)} vs {ins['symbol_count']}"
    assert (zlib.crc32(msg.encode('ascii')) & 0xffffffff) == ins['crc32'], "CRC32 mismatch"
    lex_str = ','.join(assignment[s] for s in syms)
    return f"{msg}|{lex_str}"

def solve_stripe_morgue(article):
    card = None
    groups = defaultdict(list)
    for att in article['attachments']:
        if att['name'].endswith('.json'):
            card = att['json']
        elif att['name'].startswith('shards/'):
            sid = att['name'].split('/')[-1].rsplit('.', 1)[0]
            raw = base64.b64decode(att['base64'])
            tlen = card['classification_tag_bytes'] if card else 10
            tag = raw[:tlen].decode('ascii')
            x = raw[tlen]
            ncols = (len(raw) - tlen - 1) // 2
            vals = list(struct.unpack(f'>{ncols}H', raw[tlen+1:]))
            groups[tag].append((sid, x, vals))

    p = card['field']
    deg = card['degree']
    k = deg + 1 # number of coeffs (8)
    ncols = card['value_columns']
    corrupt_n = card['corrupt_per_group']

    def lagrange_coeffs(xs, ys, p):
        # Return polynomial coefficients [c0, c1, ..., c_{k-1}] mod p
        m = len(xs)
        coeffs = [0] * m
        for i in range(m):
            # basis poly prod_{j!=i} (X - xs[j]) / (xs[i] - xs[j])
            poly = [1]
            denom = 1
            for j in range(m):
                if i == j: continue
                denom = (denom * (xs[i] - xs[j])) % p
                # multiply poly by (X - xs[j])
                new_p = [0] * (len(poly) + 1)
                for idx, c in enumerate(poly):
                    new_p[idx] = (new_p[idx] - c * xs[j]) % p
                    new_p[idx + 1] = (new_p[idx + 1] + c) % p
                poly = new_p
            scale = (ys[i] * pow(denom, -1, p)) % p
            for idx, c in enumerate(poly):
                coeffs[idx] = (coeffs[idx] + c * scale) % p
        return coeffs

    def poly_eval(coeffs, x, p):
        res = 0
        for c in reversed(coeffs):
            res = (res * x + c) % p
        return res

    import itertools
    chunks = {}
    bad_sids = []
    for tag, shards in groups.items():
        n = len(shards)
        expected_good = n - corrupt_n
        found_bad = None
        found_mat = None
        # Find subset of k shards whose interpolation on col 0 matches expected_good shards
        for comb in itertools.combinations(range(n), k):
            xs = [shards[i][1] for i in comb]
            ys0 = [shards[i][2][0] for i in comb]
            c0 = lagrange_coeffs(xs, ys0, p)
            bad = [i for i in range(n) if poly_eval(c0, shards[i][1], p) != shards[i][2][0]]
            if len(bad) == corrupt_n:
                # Verify across all columns
                good_idx = [i for i in range(n) if i not in bad]
                xs_g = [shards[i][1] for i in good_idx[:k]]
                mat = [] # k rows of ncols bytes
                ok = True
                cols_coeffs = []
                for col in range(ncols):
                    ys_g = [shards[i][2][col] for i in good_idx[:k]]
                    cc = lagrange_coeffs(xs_g, ys_g, p)
                    # check all good shards agree and all bad shards disagree
                    if any(poly_eval(cc, shards[i][1], p) != shards[i][2][col] for i in good_idx):
                        ok = False; break
                    if any(c >= 256 for c in cc):
                        ok = False; break
                    cols_coeffs.append(cc)
                if ok:
                    found_bad = [shards[i][0] for i in bad]
                    # 8 rows of 20 bytes, constant first
                    frame = bytes(cols_coeffs[col][row] for row in range(k) for col in range(ncols))
                    found_mat = frame
                    break
        assert found_mat is not None, f"Failed to decode stripe group {tag}"
        bad_sids.extend(found_bad)
        # Parse frame: try 1-byte or 2-byte index
        parsed = None
        for idx_len in [1, 2]:
            c_idx = int.from_bytes(found_mat[:idx_len], 'big')
            c_len = found_mat[idx_len]
            if idx_len + 1 + c_len + 4 <= len(found_mat):
                body = found_mat[:idx_len + 1 + c_len]
                crc = struct.unpack('>I', found_mat[idx_len+1+c_len : idx_len+1+c_len+4])[0]
                if (zlib.crc32(body) & 0xffffffff) == crc:
                    parsed = (c_idx, found_mat[idx_len+1 : idx_len+1+c_len].decode('ascii'))
                    break
        assert parsed is not None, f"Failed to parse frame CRC for group {tag}: {found_mat[:30]}"
        chunks[parsed[0]] = parsed[1]

    text = ''.join(chunks[i] for i in sorted(chunks))
    bad_str = ','.join(sorted(bad_sids))
    return f"{text}|{bad_str}"

def solve_phantom_choir(article):
    card, pilot_wav, rec_wav = None, None, None
    for att in article['attachments']:
        if att['name'].endswith('.json'):
            card = att['json']
        elif 'pilot' in att['name']:
            pilot_wav = base64.b64decode(att['base64'])
        elif att['name'].endswith('.wav'):
            rec_wav = base64.b64decode(att['base64'])

    def load_stereo_diff(raw):
        with wave.open(io.BytesIO(raw), 'rb') as wf:
            sr = wf.getframerate()
            nch = wf.getnchannels()
            data = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(float)
            if nch == 2:
                data = data.reshape(-1, 2)
                diff = (data[:, 0] - data[:, 1]) * 0.5
            else:
                diff = data
        return sr, diff

    sr, pdiff = load_stereo_diff(pilot_wav)
    sr2, rdiff = load_stereo_diff(rec_wav)
    assert sr == sr2

    # Find the two nonzero bursts in pdiff
    nz = np.abs(pdiff) > 10.0
    # Split into contiguous runs (allowing tiny single-sample zero crossings inside a burst!)
    # Use rolling max of window 25 to bridge zero-crossings
    win = 25
    env = np.convolve(nz.astype(int), np.ones(win, dtype=int), mode='same') > 0
    # Find runs of env
    starts = np.where(env & ~np.r_[False, env[:-1]])[0]
    ends = np.where(env & ~np.r_[env[1:], False])[0]
    bursts = []
    for s, e in zip(starts, ends):
        sub_nz = np.where(np.abs(pdiff[s:e+1]) > 10.0)[0]
        if len(sub_nz) > 50:
            bs = s + int(sub_nz[0])
            be = s + int(sub_nz[-1])
            bursts.append((bs, be, be - bs + 1))
    assert len(bursts) == 2, f"Expected 2 pilot bursts, got {bursts}"
    d0_act, d1_act = bursts[0][2], bursts[1][2]
    nom0, nom1 = card['nominal_pilot_samples']
    factor = (d0_act / nom0 + d1_act / nom1) / 2.0

    low_act = [f / factor for f in card['low_nominal_hz']]
    high_act = [f / factor for f in card['high_nominal_hz']]
    alpha = card['alphabet']

    def detect_sym(seg):
        n = len(seg)
        t = np.arange(n) / sr
        sw = seg * np.hanning(n)
        lmags = [abs(np.dot(sw, np.exp(-2j * np.pi * f * t))) for f in low_act]
        hmags = [abs(np.dot(sw, np.exp(-2j * np.pi * f * t))) for f in high_act]
        r = int(np.argmax(lmags))
        c = int(np.argmax(hmags))
        return alpha[r * len(high_act) + c]

    # Find active region in rdiff
    rnz = np.where(np.abs(rdiff) > 10.0)[0]
    first_nz, last_nz = int(rnz[0]), int(rnz[-1])
    active_len = last_nz - first_nz + 1

    sync = card['sync']
    n_payload = card['payload_symbols']
    n_total = len(sync) + n_payload + 7

    for d_even, d_odd in [(d0_act, d1_act), (d1_act, d0_act)]:
        n_even = (n_total + 1) // 2
        n_odd = n_total // 2
        exp_len = n_even * d_even + n_odd * d_odd
        # Try start around first_nz (and also check if exp_len matches active_len)
        starts_to_try = [first_nz + off for off in [0, -1, 1, -2, 2]]
        if abs(exp_len - active_len) > 20:
            # maybe there's leading/trailing noise; still check around first_nz
            pass
        for start in starts_to_try:
            if not (card['start_interval'][0] <= start <= card['start_interval'][1]):
                continue
            pos = start
            syms = []
            ok = True
            for i in range(n_total):
                d = d_even if i % 2 == 0 else d_odd
                seg = rdiff[pos:pos+d]
                if len(seg) < d:
                    ok = False; break
                syms.append(detect_sym(seg))
                pos += d
            if ok and ''.join(syms[:len(sync)]) == sync:
                payload = ''.join(syms[len(sync):len(sync)+n_payload])
                crc_syms = syms[len(sync)+n_payload:]
                crc_val = 0
                for ch in crc_syms:
                    crc_val = crc_val * 32 + alpha.index(ch)
                if crc_val == (zlib.crc32(payload.encode('ascii')) & 0xffffffff):
                    return payload
    raise ValueError(f"Phantom Choir failed (d0={d0_act}, d1={d1_act}, active={active_len})")

def solve_resonance_kernel(article):
    cal, ring = None, None
    for att in article['attachments']:
        if 'calibrat' in att['name']:
            cal = att['json']
        else:
            ring = att['json']
    klen = cal['kernel_length']
    c_lo, c_hi = cal['coefficient_range']
    b_lo, b_hi = cal['bias_range']
    faults = cal['faults']
    trials = cal['trials']
    expected_good = len(trials) - faults

    # y - x[0] = sum_{j=1}^{klen-1} c_j * x[j] + bias
    X = np.array([t[0][1:] + [1] for t in trials], dtype=float)
    Y = np.array([t[1] - t[0][0] for t in trials], dtype=float)
    n_u = klen # (klen-1 coeffs + 1 bias)

    rng = random.Random(42)
    kernel = None
    bias = None
    for _ in range(5000):
        idxs = rng.sample(range(len(trials)), n_u)
        A = X[idxs]
        if abs(np.linalg.det(A)) < 1e-6:
            continue
        sol = np.linalg.solve(A, Y[idxs])
        sol_int = np.round(sol).astype(int)
        if np.max(np.abs(sol - sol_int)) > 1e-4:
            continue
        cs = sol_int[:-1]
        b = int(sol_int[-1])
        if not (all(c_lo <= c <= c_hi for c in cs) and b_lo <= b <= b_hi):
            continue
        # Count exact matches across all trials
        preds = (X @ sol_int).astype(int)
        if int(np.sum(preds == Y.astype(int))) >= expected_good:
            kernel = [1] + [int(c) for c in cs]
            bias = b
            break
    assert kernel is not None, "RANSAC failed to recover Resonance Kernel"

    hist_init = ring['history_oldest_first']
    samples = ring['samples']
    target_crc = ring['message_crc32']
    ns = len(samples)

    for rot in range(ns):
        rotated = samples[rot:] + samples[:rot]
        hist = list(hist_init)
        msg_bytes = []
        ok = True
        for y in rotated:
            # newest-first: hist[-1] is delay 1, hist[-8] is delay 8
            x_new = y - bias - sum(kernel[j] * hist[-j] for j in range(1, klen))
            if not (32 <= x_new < 127):
                ok = False; break
            msg_bytes.append(x_new)
            hist.append(x_new)
        if ok:
            bmsg = bytes(msg_bytes)
            if (zlib.crc32(bmsg) & 0xffffffff) == target_crc:
                params_str = ','.join(map(str, kernel + [bias]))
                return f"{bmsg.decode('ascii')}|{params_str}"
    raise ValueError("Resonance Kernel failed to find valid rotation/CRC")

def solve_twofold_inventory(article):
    import itertools
    data = article['attachments'][0]['json']
    items = data['items']
    tmass = data['total_mass']
    tflux = data['total_flux']
    ccounts = data['class_counts']

    by_cls = defaultdict(list)
    for it in items:
        by_cls[it['class']].append(it)
    ncls = len(ccounts)
    # Build combinations per class
    cls_combos = []
    for c in range(ncls):
        arr = by_cls[c]
        k = ccounts[c]
        combos = []
        for comb in itertools.combinations(arr, k):
            m = sum(x['mass'] for x in comb)
            f = sum(x['flux'] for x in comb)
            ids = tuple(x['id'] for x in comb)
            combos.append((m, f, ids))
        cls_combos.append(combos)

    # Split classes into two balanced halves
    order = sorted(range(ncls), key=lambda c: len(cls_combos[c]), reverse=True)
    left_c, right_c = [], []
    lp, rp = 1, 1
    for c in order:
        if lp <= rp:
            left_c.append(c); lp *= max(1, len(cls_combos[c]))
        else:
            right_c.append(c); rp *= max(1, len(cls_combos[c]))

    def build_map(c_list):
        cur = [(0, 0, ())]
        for c in c_list:
            nxt = []
            for m0, f0, ids0 in cur:
                for m1, f1, ids1 in cls_combos[c]:
                    nxt.append((m0 + m1, f0 + f1, ids0 + ids1))
            cur = nxt
        return cur

    left_list = build_map(left_c)
    right_list = build_map(right_c)
    rmap = {}
    for m, f, ids in right_list:
        rmap[(m, f)] = ids
    for m, f, ids in left_list:
        need = (tmass - m, tflux - f)
        if need in rmap:
            all_ids = sorted(ids + rmap[need])
            return ','.join(all_ids)
    raise ValueError("Twofold Inventory: no subset found")

def solve_single_pass_itinerary(article):
    data = article['attachments'][0]['json']
    costs = data['costs']
    prec = data['precedence']
    n = len(costs)
    start, end = 0, n - 1

    # Prerequisite bitmask for each node (among 0..n-1)
    prereq = [0] * n
    for a, b in prec:
        prereq[b] |= (1 << a)

    # Nodes 1..n-2 are intermediate (m = n-2 bits). Map node v in 1..n-2 to bit (v-1).
    # Actually just use full bitmask over 1..n-2 (only 2^13 = 8192 states!)
    # Represent full visited set of 0..n-1? Bit 0 is always 1, bit n-1 is only visited at end.
    # Let's index mask over nodes 1..n-2 (13 bits), and check prereq using full_mask = (mask << 1) | 1.
    INF = 10**18
    full_inter = (1 << (n - 2)) - 1

    # Forward reachability + backward DP: compute min cost from (mask, u) to end!
    # Wait: even cleaner, compute forward reachable (mask, u) in popcount order,
    # then backward DP over reachable states!
    # Actually 8192 * 14 is tiny, just run backward DP over popcount from n-2 down to 0!
    from functools import lru_cache

    # Precompute valid masks (respecting precedence: if v is in mask, all prereq[v] must be in full_mask)
    valid_masks = [[] for _ in range(n - 1)]
    for mask in range(1 << (n - 2)):
        fm = (mask << 1) | 1
        ok = True
        for v in range(1, n - 1):
            if (fm & (1 << v)) and ((fm & prereq[v]) != prereq[v]):
                ok = False; break
        if ok:
            valid_masks[mask.bit_count()].append(mask)

    # dp[mask][u] = min cost to go from u (currently at u, having visited fm=(mask<<1)|1) to end
    # u in 0..n-2
    dp = {}
    # Base case: mask == full_inter
    fm_all = (full_inter << 1) | 1
    if (fm_all & prereq[end]) == prereq[end]:
        for u in range(n - 1):
            if u == 0 and n > 2: continue
            c = costs[u][end]
            if c is not None:
                dp[(full_inter, u)] = c

    for pc in range(n - 3, -1, -1):
        for mask in valid_masks[pc]:
            fm = (mask << 1) | 1
            # Possible current nodes u: if pc == 0, u == 0; else u in 1..n-2 with bit set in fm
            u_list = [0] if pc == 0 else [v for v in range(1, n - 1) if (fm & (1 << v))]
            # Possible next nodes v in 1..n-2 not in fm whose prereq is satisfied by fm
            next_vs = [v for v in range(1, n - 1) if not (fm & (1 << v)) and ((fm & prereq[v]) == prereq[v])]
            for u in u_list:
                best = INF
                for v in next_vs:
                    c = costs[u][v]
                    if c is None: continue
                    nmask = mask | (1 << (v - 1))
                    rem = dp.get((nmask, v), INF)
                    if c + rem < best:
                        best = c + rem
                if best < INF:
                    dp[(mask, u)] = best

    opt = dp.get((0, 0), INF)
    assert opt < INF, "No valid itinerary"
    # Reconstruct lexicographically smallest path
    path = [0]
    mask = 0
    u = 0
    rem_cost = opt
    while mask != full_inter:
        fm = (mask << 1) | 1
        found = False
        for v in range(1, n - 1):
            if (fm & (1 << v)) or ((fm & prereq[v]) != prereq[v]):
                continue
            c = costs[u][v]
            if c is None: continue
            nmask = mask | (1 << (v - 1))
            if c + dp.get((nmask, v), INF) == rem_cost:
                path.append(v)
                mask = nmask
                u = v
                rem_cost -= c
                found = True
                break
        assert found
    path.append(end)
    return f"{opt}|{','.join(map(str, path))}"

def solve_projective_alphabet(article):
    data = article['attachments'][0]['json']
    p = data['p']
    probes = data['probes']
    target = data['target']
    target_sha = data.get('answer_sha256')

    def eval_mobius(a, b, c, d, x):
        if x == p:
            return p if c % p == 0 else (a * pow(c, -1, p)) % p
        num = (a * x + b) % p
        den = (c * x + d) % p
        return p if den == 0 else (num * pow(den, -1, p)) % p

    def solve_3pts(pts):
        # Nullspace of 3x4 matrix over Fp: a*x + b - c*x*y - d*y = 0
        # Handle x==p (a - c*y = 0) and y==p (c*x + d = 0)
        M = []
        for x, y in pts:
            if x == p and y == p:
                M.append([0, 0, 1, 0])
            elif x == p:
                M.append([1, 0, (-y) % p, 0])
            elif y == p:
                M.append([0, 0, x % p, 1])
            else:
                M.append([x % p, 1, (-x * y) % p, (-y) % p])
        # RREF of 3x4 mod p
        A = [row[:] for row in M]
        row = 0
        pivs = []
        for col in range(4):
            piv = next((r for r in range(row, 3) if A[r][col] % p != 0), None)
            if piv is None: continue
            A[row], A[piv] = A[piv], A[row]
            inv = pow(A[row][col], -1, p)
            A[row] = [(v * inv) % p for v in A[row]]
            for r in range(3):
                if r != row and A[r][col] != 0:
                    fac = A[r][col]
                    A[r] = [(A[r][c] - fac * A[row][c]) % p for c in range(4)]
            pivs.append(col); row += 1
        if len(pivs) != 3:
            return None
        free = next(c for c in range(4) if c not in pivs)
        vec = [0] * 4
        vec[free] = 1
        for r, col in enumerate(pivs):
            vec[col] = (-A[r][free]) % p
        a, b, c, d = vec
        if (a * d - b * c) % p == 0:
            return None
        return (a, b, c, d)

    rng = random.Random(123)
    best_params = None
    best_cnt = 0
    for _ in range(500):
        pts = rng.sample(probes, 3)
        params = solve_3pts(pts)
        if params is None: continue
        a, b, c, d = params
        cnt = sum(1 for x, y in probes if eval_mobius(a, b, c, d, x) == y)
        if cnt > best_cnt:
            best_cnt = cnt
            best_params = params
            if cnt >= len(probes) - 9:
                break
    assert best_params is not None
    a, b, c, d = best_params
    # Inverse map: (d*y - b) / (-c*y + a)
    # Wait: check whether target is f(msg) or f^-1(msg)!
    for inv_flag in [True, False]:
        if inv_flag:
            aa, bb, cc, dd = d % p, (-b) % p, (-c) % p, a % p
        else:
            aa, bb, cc, dd = a, b, c, d
        vals = [eval_mobius(aa, bb, cc, dd, y) for y in target]
        if all(32 <= v < 127 for v in vals):
            ans = bytes(vals).decode('ascii')
            if not target_sha or hashlib.sha256(ans.encode()).hexdigest() == target_sha:
                return ans
    raise ValueError("Projective Alphabet decode failed")

def solve_trellis_echo(article):
    cap, exp = None, None
    for att in article['attachments']:
        if 'capture' in att['name']:
            cap = att['json']
        else:
            exp = att['json']
    mem = exp['memory']
    nch = exp['output_channels']
    state_mask = (1 << mem) - 1
    nstates = 1 << mem

    # Infer (mask, polarity) for each channel from training
    all_xs = []
    obs_ch = [[] for _ in range(nch)]
    for tr in exp['training']:
        inp = tr['input']
        out = tr['output'] if 'output' in tr else tr['encoded']
        h = 0
        for i, bch in enumerate(inp):
            b = int(bch)
            x = (h << 1) | b
            all_xs.append(x)
            for ch in range(nch):
                obs_ch[ch].append(int(out[i * nch + ch]))
            h = x & state_mask

    masks, pols = [], []
    for ch in range(nch):
        best = None
        for m in range(1, 1 << (mem + 1)):
            for pol in (0, 1):
                errs = 0
                for x, ob in zip(all_xs, obs_ch[ch]):
                    bit = ((x & m).bit_count() & 1) ^ pol
                    if bit != ob:
                        errs += 1
                if best is None or errs < best[0]:
                    best = (errs, m, pol)
        masks.append(best[1])
        pols.append(best[2])

    # Precompute transitions: for each state s, input b -> (next_state, out_bits_tuple)
    trans = []
    for s in range(nstates):
        row = []
        for b in (0, 1):
            x = (s << 1) | b
            ns = x & state_mask
            ob = tuple((((x & masks[ch]).bit_count() & 1) ^ pols[ch]) for ch in range(nch))
            row.append((ns, ob))
        trans.append(row)

    # Viterbi decoding on cap['encoded']
    enc = cap['encoded']
    T = len(enc) // nch
    INF = 10**9
    dp = [INF] * nstates
    dp[0] = 0
    parent = [None] * T

    for t in range(T):
        r_bits = tuple(int(enc[t * nch + ch]) for ch in range(nch))
        ndp = [INF] * nstates
        par = [None] * nstates
        # If in tail, input bit must be 0
        allowed_b = (0,) if t >= T - cap['tail_bits'] else (0, 1)
        for s in range(nstates):
            if dp[s] == INF: continue
            for b in allowed_b:
                ns, ob = trans[s][b]
                d = dp[s] + sum(a != c for a, c in zip(r_bits, ob))
                if d < ndp[ns]:
                    ndp[ns] = d
                    par[ns] = (s, b)
        dp = ndp
        parent[t] = par

    # Trace back from state 0
    bits = []
    s = 0
    for t in range(T - 1, -1, -1):
        ps, b = parent[t][s]
        bits.append(b)
        s = ps
    bits.reverse()

    pbytes = cap['payload_bytes']
    payload_bits = bits[:pbytes * 8]
    for lsb_first in [False, True]:
        bs = bytearray()
        for i in range(pbytes):
            chunk = payload_bits[i*8:(i+1)*8]
            val = 0
            if not lsb_first:
                for b in chunk: val = (val << 1) | b
            else:
                for idx_b, b in enumerate(chunk): val |= (b << idx_b)
            bs.append(val)
        msg_b = bytes(bs[:-4])
        crc_b = struct.unpack('>I', bytes(bs[-4:]))[0]
        if (zlib.crc32(msg_b) & 0xffffffff) == crc_b:
            msg = msg_b.decode('ascii')
            return f"{msg}|{','.join(map(str, masks))}|{''.join(map(str, pols))}"
    raise ValueError("Trellis Echo CRC check failed")

def solve_state_echo(article):
    tr_data, rec = None, None
    for att in article['attachments']:
        if 'trace' in att['name']:
            tr_data = att['json']
        else:
            rec = att['json']
    states = sorted(tr_data['states'])
    alpha = tr_data['input_symbols']
    traces = tr_data['traces']

    # 1. All first emissions are trusted
    out_tbl = {}
    for tr in traces:
        s0 = tr['start']
        a0 = tr['inputs'][0]
        y0 = tr['outputs'][0]
        if (s0, a0) in out_tbl:
            assert out_tbl[(s0, a0)] == y0
        out_tbl[(s0, a0)] = y0
    assert len(out_tbl) == len(states) * len(alpha)

    # 2. For each (s, a), vote on next state ns using second emission (s, a, b) -> y1
    # Count how many traces agree with ns for each candidate ns
    second_obs = defaultdict(list)
    for tr in traces:
        if len(tr['inputs']) >= 2:
            second_obs[(tr['start'], tr['inputs'][0])].append((tr['inputs'][1], tr['outputs'][1]))

    nxt_tbl = {}
    for s in states:
        for a in alpha:
            obs = second_obs[(s, a)]
            best_ns = max(states, key=lambda ns: sum(1 for b, y1 in obs if out_tbl[(ns, b)] == y1))
            nxt_tbl[(s, a)] = best_ns

    # Sanity check against trace endpoints
    end_ok = 0
    for tr in traces:
        cur = tr['start']
        for ch in tr['inputs']:
            cur = nxt_tbl[(cur, ch)]
        if cur == tr['end']:
            end_ok += 1
    assert end_ok == len(traces), f"Endpoint match {end_ok}/{len(traces)}"

    # 3. Decode recording
    cur = rec['initial']
    decoded = []
    for y in rec['encoded']:
        matches = [a for a in alpha if out_tbl[(cur, a)] == y]
        assert len(matches) == 1, f"Ambiguous decode at state {cur} byte {y}"
        a = matches[0]
        decoded.append(a)
        cur = nxt_tbl[(cur, a)]
    assert cur == rec['terminal'], f"Terminal state {cur} != {rec['terminal']}"
    msg = ''.join(decoded)
    assert (zlib.crc32(msg.encode('ascii')) & 0xffffffff) == rec['crc32']

    lines = [f"{s},{a},{out_tbl[(s, a)]},{nxt_tbl[(s, a)]}" for s in states for a in alpha]
    tbl_sha = hashlib.sha256('\n'.join(lines).encode('ascii')).hexdigest()
    return f"{msg}|{tbl_sha}"

def solve_anonymous_landmarks(article):
    data = article['attachments'][0]['json']
    base = data['base'] # [label, x, y]
    plate = [tuple(p) for p in data['plate']]
    plate_set = set(plate)
    target_sha = data.get('answer_sha256')

    best = (0, None)
    for swap in (False, True):
        for sx in (-1, 1):
            for sy in (-1, 1):
                for scale in range(2, 6):
                    # Map base points
                    mapped = []
                    for lbl, x, y in base:
                        nx, ny = (y, x) if swap else (x, y)
                        mapped.append((lbl, sx * scale * nx, sy * scale * ny))
                    # Vote on translation (px - mx, py - my)
                    votes = Counter()
                    for _, mx, my in mapped:
                        for px, py in plate:
                            votes[(px - mx, py - my)] += 1
                    (tx, ty), cnt = votes.most_common(1)[0]
                    if cnt > best[0]:
                        matched = sorted(lbl for lbl, mx, my in mapped if (mx + tx, my + ty) in plate_set)
                        best = (cnt, matched)
                        ans = ','.join(matched)
                        if target_sha and hashlib.sha256(ans.encode()).hexdigest() == target_sha:
                            return ans
    return ','.join(best[1])

def solve_sable_grammar(article):
    data = article['attachments'][0]['json']
    examples = data['examples']
    queries = data['queries']

    def lcp(strs):
        if not strs: return ''
        s0 = strs[0]
        for s in strs[1:]:
            i = 0
            while i < len(s0) and i < len(s) and s0[i] == s[i]:
                i += 1
            s0 = s0[:i]
        return s0

    def lcs(strs):
        return lcp([s[::-1] for s in strs])[::-1]

    # Step 1: Identify tense -> (verb_pos, subj_pos, obj_pos) and verb tense suffixes/prefixes
    by_tense = defaultdict(list)
    for ex in examples:
        words = ex['utterance'].split()
        g = ex['gloss'] # [subj, snum, verb, obj, onum, tense]
        if g[5] != '?':
            by_tense[g[5]].append((words, g))

    tenses = sorted(by_tense.keys())
    # For each tense and each position 0,1,2, compute LCP and LCS
    # The verb position has a tense-specific suffix (or prefix) that varies by tense,
    # while subj and obj positions share role prefixes/suffixes across tenses!
    # Even better: check correlation of stems with g[0] (subj), g[2] (verb), g[3] (obj)!
    role_pos = {} # tense -> {'S': p, 'V': p, 'O': p}
    for t in tenses:
        exs = by_tense[t]
        # For each word position pos in 0,1,2 and each lexical field fi in {0:'S', 2:'V', 3:'O'}:
        # If position pos corresponds to field fi, then two examples with the SAME gloss g[fi]
        # (and same number for S/O) will have IDENTICAL words[pos]!
        scores = {}
        for pos in range(3):
            for fi, rname in [(0, 'S'), (2, 'V'), (3, 'O')]:
                groups = defaultdict(set)
                for words, g in exs:
                    if g[fi] == '?': continue
                    key = (g[fi], g[fi+1]) if rname in ('S', 'O') else g[fi]
                    if rname in ('S', 'O') and g[fi+1] == '?': continue
                    groups[key].add(words[pos])
                # Consistency: fraction of keys with only 1 unique word
                if groups:
                    cons = sum(1 for v in groups.values() if len(v) == 1) / len(groups)
                else:
                    cons = 0
                scores[(pos, rname)] = cons
        # Pick best permutation of ('S', 'V', 'O') to (0, 1, 2)
        import itertools
        best_perm = max(itertools.permutations(['S', 'V', 'O']),
                        key=lambda perm: sum(scores[(pos, perm[pos])] for pos in range(3)))
        role_pos[t] = {best_perm[pos]: pos for pos in range(3)}

    # Step 2: Infer affixes
    # Verb affixes per tense (prefix + suffix)
    verb_aff = {}
    for t in tenses:
        vp = role_pos[t]['V']
        vwords = [w[vp] for w, _ in by_tense[t]]
        verb_aff[t] = (lcp(vwords), lcs(vwords))

    # Subject and Object role affixes (prefix + suffix across all examples)
    s_words = [w[role_pos[t]['S']] for t in tenses for w, _ in by_tense[t]]
    o_words = [w[role_pos[t]['O']] for t in tenses for w, _ in by_tense[t]]
    s_pre, s_suf = lcp(s_words), lcs(s_words)
    o_pre, o_suf = lcp(o_words), lcs(o_words)

    def strip_aff(w, pre, suf):
        return w[len(pre): len(w) - len(suf) if suf else len(w)]

    # Bare noun forms (with role affix stripped)
    bare_to_noun_num = {} # bare -> (noun, num)
    one_bares, many_bares = [], []
    noun_to_bare = defaultdict(dict) # noun -> {num: bare}
    verb_stem_to_gloss = {}

    for t in tenses:
        sp, vp, op = role_pos[t]['S'], role_pos[t]['V'], role_pos[t]['O']
        vpre, vsuf = verb_aff[t]
        for words, g in by_tense[t]:
            # Verb
            if g[2] != '?':
                vstem = strip_aff(words[vp], vpre, vsuf)
                verb_stem_to_gloss[vstem] = g[2]
            # Subject & Object
            for pos, pre, suf, n_idx, num_idx in [(sp, s_pre, s_suf, 0, 1), (op, o_pre, o_suf, 3, 4)]:
                bare = strip_aff(words[pos], pre, suf)
                if g[num_idx] == 'one': one_bares.append(bare)
                elif g[num_idx] == 'many': many_bares.append(bare)
                if g[n_idx] != '?' and g[num_idx] != '?':
                    bare_to_noun_num[bare] = (g[n_idx], g[num_idx])
                    noun_to_bare[g[n_idx]][g[num_idx]] = bare

    # Infer regular singular and plural suffixes on bare nouns!
    one_suf = lcs(one_bares)
    one_pre = lcp(one_bares)
    # Regular many suffix: find most common suffix difference where bare_one and bare_many share the same stem
    reg_many_sufs = Counter()
    reg_many_pres = Counter()
    stem_to_noun = {}
    for noun, d in noun_to_bare.items():
        if 'one' in d:
            stem = strip_aff(d['one'], one_pre, one_suf)
            stem_to_noun[stem] = noun
            if 'many' in d:
                bm = d['many']
                if bm.startswith(stem):
                    reg_many_sufs[bm[len(stem):]] += 1
                if bm.endswith(stem):
                    reg_many_pres[bm[:len(bm)-len(stem)]] += 1
    many_suf = reg_many_sufs.most_common(1)[0][0] if reg_many_sufs else lcs(many_bares)
    many_pre = reg_many_pres.most_common(1)[0][0] if reg_many_pres else ''
    # Also map any bare_many with regular many_suf to stem -> noun
    for bare, (noun, num) in list(bare_to_noun_num.items()):
        if num == 'many' and many_suf and bare.endswith(many_suf):
            st = strip_aff(bare, many_pre, many_suf)
            if st not in stem_to_noun:
                # only trust if it doesn't collide or noun not already in regular stems
                stem_to_noun.setdefault(st, noun)

    # Identify each word in a query by its affixes!
    def identify_tense(words):
        matches = []
        for t in tenses:
            sp, vp, op = role_pos[t]['S'], role_pos[t]['V'], role_pos[t]['O']
            vpre, vsuf = verb_aff[t]
            w_s, w_v, w_o = words[sp], words[vp], words[op]
            if (w_s.startswith(s_pre) and w_s.endswith(s_suf) and
                w_o.startswith(o_pre) and w_o.endswith(o_suf) and
                w_v.startswith(vpre) and w_v.endswith(vsuf)):
                vstem = strip_aff(w_v, vpre, vsuf)
                if vstem in verb_stem_to_gloss:
                    matches.append((t, vstem))
        assert len(matches) == 1, f"Ambiguous tense for {words}: {matches}"
        return matches[0]

    def decode_bare_noun(bare):
        if bare in bare_to_noun_num:
            return bare_to_noun_num[bare]
        if one_suf and bare.endswith(one_suf) and bare.startswith(one_pre):
            st = strip_aff(bare, one_pre, one_suf)
            if st in stem_to_noun:
                return (stem_to_noun[st], 'one')
        if many_suf and bare.endswith(many_suf) and bare.startswith(many_pre):
            st = strip_aff(bare, many_pre, many_suf)
            if st in stem_to_noun:
                return (stem_to_noun[st], 'many')
        raise ValueError(f"Unknown bare noun: {bare}")

    out_glosses = []
    for q in queries:
        words = q.split()
        t, vstem = identify_tense(words)
        sp, vp, op = role_pos[t]['S'], role_pos[t]['V'], role_pos[t]['O']
        s_noun, s_num = decode_bare_noun(strip_aff(words[sp], s_pre, s_suf))
        o_noun, o_num = decode_bare_noun(strip_aff(words[op], o_pre, o_suf))
        verb = verb_stem_to_gloss[vstem]
        out_glosses.append(f"{s_noun}-{s_num}-{verb}-{o_noun}-{o_num}-{t}".lower())
    return '|'.join(out_glosses)

def solve_triangular_function(article):
    data = article['attachments'][0]['json']
    w = data['width']
    probes = data['probes']
    target = data['target']
    target_sha = data.get('answer_sha256')

    # Recover g_i(x_0..x_{i-1}) = y_i ^ x_i for each i in 0..w-1 via GF(2) Gaussian elimination
    funcs = []
    for i in range(w):
        # Monomials: [const=1] + [x_j for j<i] + [x_p*x_q for p<q<i]
        pairs = [(p, q) for p in range(i) for q in range(p + 1, i)]
        ncols = 1 + i + len(pairs)
        # Build bitmask rows: bit c is col c, bit ncols is rhs
        basis = {} # pivot_col -> int_row
        for x, y in probes:
            rhs = ((y >> i) ^ (x >> i)) & 1
            row = 1 # const term at col 0
            for j in range(i):
                if (x >> j) & 1:
                    row |= (1 << (1 + j))
            for pidx, (p, q) in enumerate(pairs):
                if ((x >> p) & 1) and ((x >> q) & 1):
                    row |= (1 << (1 + i + pidx))
            if rhs:
                row |= (1 << ncols)
            # Reduce against basis
            while True:
                low = row & ((1 << ncols) - 1)
                if low == 0:
                    assert (row >> ncols) == 0, f"Inconsistent GF(2) eq at bit {i}"
                    break
                piv = low.bit_length() - 1
                if piv in basis:
                    row ^= basis[piv]
                else:
                    basis[piv] = row
                    break
        # Back-substitute
        sol = [0] * ncols
        for piv in sorted(basis.keys()):
            row = basis[piv]
            val = (row >> ncols) & 1
            rem = row & ((1 << piv) - 1)
            while rem:
                lsb = rem & -rem
                c = lsb.bit_length() - 1
                val ^= sol[c]
                rem ^= lsb
            sol[piv] = val
        const = sol[0]
        lin_mask = sum(sol[1 + j] << j for j in range(i))
        quad_pairs = [pairs[pidx] for pidx in range(len(pairs)) if sol[1 + i + pidx]]
        funcs.append((const, lin_mask, quad_pairs))

    # Invert target words
    def invert_word(y):
        x = 0
        for i in range(w):
            const, lin_mask, quad_pairs = funcs[i]
            g = const ^ ((x & lin_mask).bit_count() & 1)
            for p, q in quad_pairs:
                if ((x >> p) & 1) and ((x >> q) & 1):
                    g ^= 1
            xi = ((y >> i) & 1) ^ g
            x |= (xi << i)
        return x

    raw = b''.join(invert_word(y).to_bytes(w // 8, 'little') for y in target).rstrip(b'\x00')
    ans = raw.decode('ascii')
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_reservoir_relay(article):
    from collections import deque
    data = article['attachments'][0]['json']
    n = data['nodes']
    edges = data['edges'] # [id, u, v, cap, cost]
    demand = data['demand']

    # Build residual graph for exact integer SPFA min-cost max-flow
    adj = [[] for _ in range(n)]
    edge_refs = []
    def add_edge(u, v, cap, cost):
        idx_f = len(adj[u])
        idx_r = len(adj[v])
        adj[u].append([v, cap, cost, idx_r, 0]) # [to, cap, cost, rev_idx, flow]
        adj[v].append([u, 0, -cost, idx_f, 0])
        return (u, idx_f)

    for eid, u, v, cap, cost in edges:
        edge_refs.append((eid, add_edge(u, v, cap, cost)))

    src, sink = 0, n - 1
    total_flow = 0
    total_cost = 0
    INF = 10**30

    while total_flow < demand:
        dist = [INF] * n
        in_q = [False] * n
        par = [None] * n
        dist[src] = 0
        q = deque([src])
        in_q[src] = True
        while q:
            u = q.popleft()
            in_q[u] = False
            for ei, e in enumerate(adj[u]):
                v, cap, cost, _, _ = e
                if cap > 0 and dist[u] + cost < dist[v]:
                    dist[v] = dist[u] + cost
                    par[v] = (u, ei)
                    if not in_q[v]:
                        q.append(v); in_q[v] = True
        assert dist[sink] < INF, "Insufficient capacity in Reservoir Relay"
        push = demand - total_flow
        cur = sink
        while cur != src:
            u, ei = par[cur]
            push = min(push, adj[u][ei][1])
            cur = u
        cur = sink
        while cur != src:
            u, ei = par[cur]
            e = adj[u][ei]
            e[1] -= push
            e[4] += push
            rev = adj[cur][e[3]]
            rev[1] += push
            rev[4] -= push
            cur = u
        total_flow += push
        total_cost += push * dist[sink]

    used = []
    for eid, (u, ei) in edge_refs:
        fl = adj[u][ei][4]
        if fl > 0:
            used.append((eid, fl))
    used.sort(key=lambda x: x[0])
    return f"{total_cost}|{','.join(f'{eid}:{fl}' for eid, fl in used)}"

def solve_trajectory_forge(article):
    data = article['attachments'][0]['json']
    frames = sorted(data['frames'], key=lambda f: f['tick'])
    x0, y0 = data['anchored_position']
    v_lo, v_hi = data['velocity_bounds']
    a_lo, a_hi = data['acceleration_bounds']

    ticks = [f['tick'] for f in frames]
    pts_sets = [set((p[0], p[1]) for p in f['points']) for f in frames]
    xs_sets = [set(p[0] for p in f['points']) for f in frames]
    ys_sets = [set(p[1] for p in f['points']) for f in frames]

    valid_x = []
    for vx in range(v_lo, v_hi + 1):
        for ax in range(a_lo, a_hi + 1):
            if all((x0 + vx * t + ax * t * (t - 1) // 2) in xs_sets[i] for i, t in enumerate(ticks)):
                valid_x.append((vx, ax))

    valid_y = []
    for vy in range(v_lo, v_hi + 1):
        for ay in range(a_lo, a_hi + 1):
            if all((y0 + vy * t + ay * t * (t - 1) // 2) in ys_sets[i] for i, t in enumerate(ticks)):
                valid_y.append((vy, ay))

    found = []
    for vx, ax in valid_x:
        for vy, ay in valid_y:
            coords = [(x0 + vx * t + ax * t * (t - 1) // 2, y0 + vy * t + ay * t * (t - 1) // 2) for t in ticks]
            if all(coords[i] in pts_sets[i] for i in range(len(ticks))):
                found.append((vx, vy, ax, ay, coords))
    assert len(found) == 1, f"Expected 1 trajectory, got {len(found)}"
    vx, vy, ax, ay, coords = found[0]
    c_str = ';'.join(f"{x},{y}" for x, y in coords)
    return f"{x0},{y0},{vx},{vy},{ax},{ay}|{c_str}"

def solve_column_cipher(article):
    data = article['attachments'][0]['json']
    probes = data['probes']
    target = data['target']
    length = data['length']
    target_sha = data.get('answer_sha256')
    # Determine block size from prompt or gcd of lengths
    word_to_num = {'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12}
    m = re.search(r'every\s+([a-z]+|\d+)[- ]symbol block', article['prompt'].lower())
    B = int(m.group(1)) if m.group(1).isdigit() else word_to_num[m.group(1)]

    blocks = []
    for p_in, p_out in probes:
        for i in range(0, len(p_in), B):
            blocks.append((p_in[i:i+B], p_out[i:i+B]))

    # Find for each output col j, which input col src gives a consistent bijection in[src] -> out[j]
    perm = [None] * B # out[j] = sub[in[perm[j]]]
    sub = {}
    for j in range(B):
        for src in range(B):
            f, inv = {}, {}
            ok = True
            for bi, bo in blocks:
                ci, co = bi[src], bo[j]
                if ci in f and f[ci] != co:
                    ok = False; break
                if co in inv and inv[co] != ci:
                    ok = False; break
                f[ci] = co; inv[co] = ci
            if ok:
                perm[j] = src
                for k, v in f.items():
                    if k in sub:
                        assert sub[k] == v
                    sub[k] = v
                break
        assert perm[j] is not None, f"Column Cipher failed for col {j}"

    inv_sub = {v: k for k, v in sub.items()}
    # Invert target
    out = []
    for i in range(0, len(target), B):
        blk_out = target[i:i+B]
        blk_in = [''] * B
        for j in range(B):
            blk_in[perm[j]] = inv_sub[blk_out[j]]
        out.append(''.join(blk_in))
    ans = ''.join(out)[:length]
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_anonymous_scans(article):
    import itertools
    data = article['attachments'][0]['json']
    glob = [tuple(p) for p in data['global']]
    need = data['matching_points']
    scans = sorted(data['scans'], key=lambda s: s['id'])

    res_parts = []
    for sc in scans:
        pts = [tuple(p) for p in sc['points']]
        found = None
        for perm in itertools.permutations([0, 1, 2]):
            for signs in itertools.product([-1, 1], repeat=3):
                mapped = [(signs[0]*p[perm[0]], signs[1]*p[perm[1]], signs[2]*p[perm[2]]) for p in pts]
                votes = Counter()
                for mx, my, mz in mapped:
                    for gx, gy, gz in glob:
                        votes[(gx - mx, gy - my, gz - mz)] += 1
                (tx, ty, tz), cnt = votes.most_common(1)[0]
                if cnt == need:
                    found = (perm, signs, (tx, ty, tz))
                    break
            if found: break
        assert found is not None, f"Anonymous Scans failed for {sc['id']}"
        perm, signs, (tx, ty, tz) = found
        vals = list(perm) + list(signs) + [tx, ty, tz]
        res_parts.append(f"{sc['id']}:{','.join(map(str, vals))}")
    return ';'.join(res_parts)

def solve_interaction_ghost(article):
    from scipy.optimize import linprog
    data = article['attachments'][0]['json']
    nf = data['features']
    bnd = data['bound']
    corrupt_n = data['corrupt_rows']
    rows = data['rows']
    n = len(rows)
    expected_good = n - corrupt_n
    Y = np.array([r['output'] for r in rows], dtype=float)
    F = np.array([r['features'] for r in rows], dtype=float)

    for i in range(nf):
        for j in range(i + 1, nf):
            # Design matrix: [1, f0..f5, f_i*f_j] (8 cols)
            X = np.column_stack([np.ones(n), F, F[:, i] * F[:, j]])
            # L1 regression via LP: vars = [w(8), u(n)] minimizing sum(u) s.t. -u <= Xw - Y <= u
            c = np.concatenate([np.zeros(nf + 2), np.ones(n)])
            A_ub = np.vstack([
                np.hstack([X, -np.eye(n)]),
                np.hstack([-X, -np.eye(n)]),
            ])
            b_ub = np.concatenate([Y, -Y])
            bounds = [(-bnd, bnd)] * (nf + 2) + [(0, None)] * n
            res = linprog(c, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method='highs')
            if res.success:
                w = np.round(res.x[:nf + 2]).astype(int)
                if w[-1] != 0 and all(-bnd <= int(v) <= bnd for v in w):
                    preds = np.round(X @ w).astype(int)
                    bad_idx = [k for k in range(n) if preds[k] != rows[k]['output']]
                    if len(bad_idx) == corrupt_n:
                        bad_ids = sorted(rows[k]['id'] for k in bad_idx)
                        return f"{i},{j}|{','.join(map(str, w))}|{','.join(bad_ids)}"
    # Fallback RANSAC if L1 missed
    rng = random.Random(77)
    for i in range(nf):
        for j in range(i + 1, nf):
            X = np.column_stack([np.ones(n), F, F[:, i] * F[:, j]])
            for _ in range(1000):
                idxs = rng.sample(range(n), nf + 2)
                A = X[idxs]
                if abs(np.linalg.det(A)) < 1e-6: continue
                w_f = np.linalg.solve(A, Y[idxs])
                w = np.round(w_f).astype(int)
                if np.max(np.abs(w_f - w)) > 1e-4: continue
                if w[-1] != 0 and all(-bnd <= int(v) <= bnd for v in w):
                    preds = np.round(X @ w).astype(int)
                    bad_idx = [k for k in range(n) if preds[k] != rows[k]['output']]
                    if len(bad_idx) == corrupt_n:
                        bad_ids = sorted(rows[k]['id'] for k in bad_idx)
                        return f"{i},{j}|{','.join(map(str, w))}|{','.join(bad_ids)}"
    raise ValueError("Interaction Ghost failed")

def solve_projection_calc(article):
    from scipy.optimize import linprog
    data = article['attachments'][0]['json']
    W, H = data['width'], data['height']
    ncells = W * H
    max_c = data['max_cell']
    rtot = data['row_totals']
    ctot = data['column_totals']
    meas = data['measurements']
    faults = data['faults']
    nm = len(meas)

    # First try super-fast L1 LP relaxation!
    M = np.array([m['mask'] for m in meas], dtype=float)
    R = np.array([m['reading'] for m in meas], dtype=float)
    eq_rows = []
    eq_rhs = []
    for r in range(H):
        row = np.zeros(ncells); row[r*W:(r+1)*W] = 1
        eq_rows.append(row); eq_rhs.append(rtot[r])
    for c in range(W):
        row = np.zeros(ncells); row[c::W] = 1
        eq_rows.append(row); eq_rhs.append(ctot[c])
    A_eq_x = np.array(eq_rows)
    b_eq = np.array(eq_rhs, dtype=float)

    # Try L1 LP: vars = [x(ncells), u(nm)]
    c_lp = np.concatenate([np.zeros(ncells), np.ones(nm)])
    A_ub = np.vstack([
        np.hstack([M, -np.eye(nm)]),
        np.hstack([-M, -np.eye(nm)]),
    ])
    b_ub = np.concatenate([R, -R])
    A_eq = np.hstack([A_eq_x, np.zeros((len(eq_rhs), nm))])
    bounds_lp = [(0, max_c)] * ncells + [(0, None)] * nm
    res = linprog(c_lp, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds_lp, method='highs')
    if res.success:
        x = np.round(res.x[:ncells]).astype(int)
        if np.all((x >= 0) & (x <= max_c)) and np.all(A_eq_x @ x == b_eq):
            preds = (M @ x).astype(int)
            bad = [meas[k]['id'] for k in range(nm) if preds[k] != meas[k]['reading']]
            if len(bad) == faults:
                return f"{''.join(map(str, x))}|{','.join(sorted(bad))}"

    # Fallback: exact MILP with big-M fault indicators z[0..nm-1]
    BIGM = ncells * max_c + 50
    nvars = ncells + nm
    rows_A, lb, ub = [], [], []
    for r in range(len(eq_rhs)):
        row = np.zeros(nvars); row[:ncells] = A_eq_x[r]
        rows_A.append(row); lb.append(b_eq[r]); ub.append(b_eq[r])
    # sum(z) == faults
    row = np.zeros(nvars); row[ncells:] = 1
    rows_A.append(row); lb.append(faults); ub.append(faults)
    # M[k]@x - BIGM*z[k] <= R[k]  and  M[k]@x + BIGM*z[k] >= R[k]
    for k in range(nm):
        r1 = np.zeros(nvars); r1[:ncells] = M[k]; r1[ncells + k] = -BIGM
        rows_A.append(r1); lb.append(-np.inf); ub.append(R[k])
        r2 = np.zeros(nvars); r2[:ncells] = M[k]; r2[ncells + k] = BIGM
        rows_A.append(r2); lb.append(R[k]); ub.append(np.inf)
    lo = np.zeros(nvars)
    hi = np.array([max_c]*ncells + [1]*nm, dtype=float)
    res_m = milp(c=np.zeros(nvars), integrality=np.ones(nvars), bounds=Bounds(lo, hi), constraints=LinearConstraint(np.array(rows_A), lb, ub))
    assert res_m.success, f"Projection Calc MILP failed: {res_m.message}"
    x = np.round(res_m.x[:ncells]).astype(int)
    preds = (M @ x).astype(int)
    bad = [meas[k]['id'] for k in range(nm) if preds[k] != meas[k]['reading']]
    assert len(bad) == faults
    return f"{''.join(map(str, x))}|{','.join(sorted(bad))}"

def solve_ivory_mosaic(article):
    data = article['attachments'][0]['json']
    N = data['size']
    row_clues = data['rows']
    col_clues = data['columns']
    quads = data['quadrants'] # [TL, TR, BL, BR]
    diags = data['diagonals'] # [main, anti]

    # Generate possible run-tuples for each line
    def expand_runs(clue):
        runs = clue['runs']
        tot = clue['total']
        nones = [i for i, r in enumerate(runs) if r is None]
        known_sum = sum(r for r in runs if r is not None)
        rem = tot - known_sum
        if len(nones) == 0:
            return [tuple(runs)]
        elif len(nones) == 1:
            rr = list(runs); rr[nones[0]] = rem
            return [tuple(rr)]
        elif len(nones) == 2:
            res = []
            for a in range(1, rem):
                b = rem - a
                rr = list(runs); rr[nones[0]] = a; rr[nones[1]] = b
                res.append(tuple(rr))
            return res
        else:
            raise ValueError("More than 2 missing runs")

    row_opts = [expand_runs(c) for c in row_clues]
    col_opts = [expand_runs(c) for c in col_clues]

    # Given a line of length N with values in {-1, 0, 1} and a fixed run tuple,
    # compute bitmasks (can0, can1) of which cells can be 0 or 1 in any valid placement.
    # Returns None if impossible.
    def line_dp(line, runs):
        K = len(runs)
        # Precompute prefix sums of 0s and 1s for O(1) validity checks
        has0 = [0] * (N + 1)
        has1 = [0] * (N + 1)
        for i in range(N):
            has0[i + 1] = has0[i] + (1 if line[i] == 0 else 0)
            has1[i + 1] = has1[i] + (1 if line[i] == 1 else 0)

        # Forward DP: fwd[k][pos] = can first k runs fit in line[:pos] (ending before pos)?
        # Better: fwd[k][pos] = True if runs[:k] can be placed in 0..pos-1 with pos-1 being end or gap
        # Standard formulation: pos in 0..N+1 (with virtual empty cell at index N)
        # Place run k at [s, s + L - 1] followed by empty cell at s + L (if s + L < N, line[s+L] != 1)
        fwd = [[False] * (N + 2) for _ in range(K + 1)]
        fwd[0][0] = True
        for p in range(N):
            if fwd[0][p] and line[p] != 1:
                fwd[0][p + 1] = True
        if fwd[0][N]:
            fwd[0][N + 1] = True

        for k in range(K):
            L = runs[k]
            fk = fwd[k]
            fk1 = fwd[k + 1]
            for s in range(N - L + 1):
                if not fk[s]: continue
                # Run occupies [s, s+L-1]: cannot have 0
                if has0[s + L] - has0[s] > 0: continue
                # Cell at s+L (if < N) must not be 1
                if s + L < N and line[s + L] == 1: continue
                nxt = s + L + 1
                fk1[nxt] = True
            # Propagate empty cells in fk1
            for p in range(N):
                if fk1[p] and line[p] != 1:
                    fk1[p + 1] = True
            if fk1[N]:
                fk1[N + 1] = True

        if not fwd[K][N + 1]:
            return None

        # Backward DP: bwd[k][pos] = can runs[k:] be placed starting at or after pos?
        bwd = [[False] * (N + 2) for _ in range(K + 1)]
        bwd[K][N + 1] = True
        bwd[K][N] = True
        for p in range(N - 1, -1, -1):
            if bwd[K][p + 1] and line[p] != 1:
                bwd[K][p] = True

        can0 = 0
        can1 = 0
        # Empty cells after last run
        for p in range(N):
            if fwd[K][p] and line[p] != 1 and bwd[K][p + 1]:
                can0 |= (1 << p)

        for k in range(K - 1, -1, -1):
            L = runs[k]
            fk = fwd[k]
            bk = bwd[k]
            bk1 = bwd[k + 1]
            # Difference array to mark can1 efficiently
            ones_diff = [0] * (N + 2)
            for s in range(N - L + 1):
                if has0[s + L] - has0[s] > 0: continue
                if s + L < N and line[s + L] == 1: continue
                nxt = s + L + 1
                if bk1[nxt]:
                    bk[s] = True
                    if fk[s]:
                        ones_diff[s] += 1
                        ones_diff[s + L] -= 1
                        if s + L < N:
                            can0 |= (1 << (s + L))
            # Propagate empty cells backward in bk, and mark can0 for gaps before run k
            for p in range(N - 1, -1, -1):
                if bk[p + 1] and line[p] != 1:
                    bk[p] = True
                    if fk[p]:
                        can0 |= (1 << p)
            cur = 0
            for p in range(N):
                cur += ones_diff[p]
                if cur > 0:
                    can1 |= (1 << p)
        return (can0, can1)

    def propagate(grid, r_opts, c_opts):
        grid = [row[:] for row in grid]
        r_opts = [list(o) for o in r_opts]
        c_opts = [list(o) for o in c_opts]
        dirty_r = set(range(N))
        dirty_c = set(range(N))

        while True:
            changed = False
            # 1. Rows
            while dirty_r:
                r = dirty_r.pop()
                line = grid[r]
                new_opts = []
                tot_can0, tot_can1 = 0, 0
                for runs in r_opts[r]:
                    res = line_dp(line, runs)
                    if res is not None:
                        new_opts.append(runs)
                        tot_can0 |= res[0]
                        tot_can1 |= res[1]
                if not new_opts:
                    return None
                r_opts[r] = new_opts
                for c in range(N):
                    if line[c] == -1:
                        b0 = (tot_can0 >> c) & 1
                        b1 = (tot_can1 >> c) & 1
                        if not b0 and not b1: return None
                        if b0 and not b1:
                            grid[r][c] = 0; dirty_c.add(c); changed = True
                        elif b1 and not b0:
                            grid[r][c] = 1; dirty_c.add(c); changed = True

            # 2. Cols
            while dirty_c:
                c = dirty_c.pop()
                line = [grid[r][c] for r in range(N)]
                new_opts = []
                tot_can0, tot_can1 = 0, 0
                for runs in c_opts[c]:
                    res = line_dp(line, runs)
                    if res is not None:
                        new_opts.append(runs)
                        tot_can0 |= res[0]
                        tot_can1 |= res[1]
                if not new_opts:
                    return None
                c_opts[c] = new_opts
                for r in range(N):
                    if grid[r][c] == -1:
                        b0 = (tot_can0 >> r) & 1
                        b1 = (tot_can1 >> r) & 1
                        if not b0 and not b1: return None
                        if b0 and not b1:
                            grid[r][c] = 0; dirty_r.add(r); changed = True
                        elif b1 and not b0:
                            grid[r][c] = 1; dirty_r.add(r); changed = True

            # 3. Quadrants and Diagonals count constraints
            half = N // 2
            groups = [
                ([(r, c) for r in range(half) for c in range(half)], quads[0]),
                ([(r, c) for r in range(half) for c in range(half, N)], quads[1]),
                ([(r, c) for r in range(half, N) for c in range(half)], quads[2]),
                ([(r, c) for r in range(half, N) for c in range(half, N)], quads[3]),
                ([(i, i) for i in range(N)], diags[0]),
                ([(i, N - 1 - i) for i in range(N)], diags[1]),
            ]
            for cells, target in groups:
                ones = sum(1 for r, c in cells if grid[r][c] == 1)
                unks = [(r, c) for r, c in cells if grid[r][c] == -1]
                if ones > target or ones + len(unks) < target:
                    return None
                if unks:
                    if ones == target:
                        for r, c in unks:
                            grid[r][c] = 0; dirty_r.add(r); dirty_c.add(c); changed = True
                    elif ones + len(unks) == target:
                        for r, c in unks:
                            grid[r][c] = 1; dirty_r.add(r); dirty_c.add(c); changed = True

            if not changed and not dirty_r and not dirty_c:
                break
        return grid, r_opts, c_opts

    def solve_bt(grid, r_opts, c_opts):
        res = propagate(grid, r_opts, c_opts)
        if res is None:
            return None
        grid, r_opts, c_opts = res
        # Find an unknown cell; prefer a line with fewest options > 1 or fewest unknowns
        best_cell = None
        best_score = 10**9
        for r in range(N):
            for c in range(N):
                if grid[r][c] == -1:
                    sc = len(r_opts[r]) + len(c_opts[c])
                    if sc < best_score:
                        best_score = sc
                        best_cell = (r, c)
        if best_cell is None:
            return grid
        r, c = best_cell
        for val in (1, 0):
            g2 = [row[:] for row in grid]
            g2[r][c] = val
            ans = solve_bt(g2, r_opts, c_opts)
            if ans is not None:
                return ans
        return None

    init_grid = [[-1] * N for _ in range(N)]
    sol = solve_bt(init_grid, row_opts, col_opts)
    assert sol is not None, "Ivory Mosaic failed"
    return ''.join(str(sol[r][c]) for r in range(N) for c in range(N))

def solve_violet_transit(article):
    import heapq
    data = article['attachments'][0]['json']
    nodes = data['nodes']
    node_idx = {nm: i for i, nm in enumerate(nodes)}
    start = 0
    end = len(nodes) - 1
    cp0, cp1 = node_idx[data['checkpoints'][0]], node_idx[data['checkpoints'][1]]
    max_e = data['energy']
    max_r = data['risk']
    deadline = data['deadline']
    perm_col = data['permit_color']
    perm_disc = data['permit_discount']
    chg_fee = data['change_fee']

    adj = defaultdict(list)
    all_cols = set()
    for eid, u_nm, v_nm, toll, dur, ene, risk, col, per, pha, osp in data['edges']:
        u, v = node_idx[u_nm], node_idx[v_nm]
        adj[u].append((eid, v, toll, dur, ene, risk, col, per, pha, osp))
        all_cols.add(col)
    col_list = sorted(all_cols)
    col_bit = {c: (1 << i) for i, c in enumerate(col_list)}
    full_col_mask = (1 << len(col_list)) - 1

    # Dijkstra over (cost, time, path_tuple, voucher_id, node, cp_stage, v_used, cmask, last_col, energy, risk)
    # Pareto dominance per (node, cp_stage, v_used, cmask, last_col) storing list of (time, energy, risk)
    pq = [(0, 0, (nodes[start],), '', start, 0, 0, 0, -1, 0, 0)]
    pareto = defaultdict(list)

    while pq:
        cost, t, path, vid, u, cp, vused, cmask, lcol, ene, rsk = heapq.heappop(pq)
        key = (u, cp, vused, cmask, lcol)
        # Check dominance: since popped in (cost, time, path, vid) order, any prior entry has <= cost and if equal, <= (time, path, vid)
        dominated = False
        for pt, pe, pr in pareto[key]:
            if pt <= t and pe <= ene and pr <= rsk:
                dominated = True; break
        if dominated:
            continue
        # Remove entries dominated by this? No, prior entries had <= cost, so keep them.
        pareto[key].append((t, ene, rsk))

        if u == end and cp == 2 and vused == 1 and cmask == full_col_mask:
            return f"{'>'.join(path)}|{vid}|{cost}|{t}"

        for eid, v, toll, dur, de, dr, col, per, pha, osp in adj[u]:
            ne = ene + de
            nr = rsk + dr
            if ne > max_e or nr > max_r:
                continue
            rem = (t - pha) % per
            dep = t if rem < osp else t + (per - rem)
            arr = dep + dur
            if arr > deadline:
                continue
            # Checkpoints in order
            ncp = cp
            if cp == 0 and v == cp0:
                ncp = 1
            elif cp == 1 and v == cp1:
                ncp = 2
            ncmask = cmask | col_bit[col]
            cf = chg_fee if (lcol != -1 and lcol != col) else 0
            npath = path + (nodes[v],)

            # Option 1: don't use voucher on this edge
            nc1 = cost + toll + cf
            heapq.heappush(pq, (nc1, arr, npath, vid, v, ncp, vused, ncmask, col, ne, nr))

            # Option 2: use voucher on this edge (only if cp >= 1 BEFORE this edge, vused == 0, and col == perm_col)
            if cp >= 1 and vused == 0 and col == perm_col:
                dtoll = max(0, toll - perm_disc)
                nc2 = cost + dtoll + cf
                heapq.heappush(pq, (nc2, arr, npath, eid, v, ncp, 1, ncmask, col, ne, nr))

    raise ValueError("Violet Transit: no valid route found")

def solve_fracture_plane(article):
    data = article['attachments'][0]['json']
    n = data['vertices']
    W = data['diagonal_cost']

    # dp[i][j] = (cost, sorted_tuple_of_internal_diagonals_strictly_inside_(i, j))
    dp = [[(0, ()) for _ in range(n)] for _ in range(n)]
    for length in range(2, n):
        for i in range(n - length):
            j = i + length
            best_cost = 10**18
            best_diags = None
            for k in range(i + 1, j):
                c = dp[i][k][0] + dp[k][j][0]
                extra = []
                if k - i > 1:
                    c += W[i][k]
                    extra.append((i, k))
                if j - k > 1:
                    c += W[k][j]
                    extra.append((k, j))
                if c <= best_cost:
                    diags = tuple(sorted(dp[i][k][1] + dp[k][j][1] + tuple(extra)))
                    if c < best_cost or (c == best_cost and (best_diags is None or diags < best_diags)):
                        best_cost = c
                        best_diags = diags
            dp[i][j] = (best_cost, best_diags)

    opt_cost, opt_diags = dp[0][n - 1]
    assert len(opt_diags) == n - 3
    d_str = ','.join(f"{a}-{b}" for a, b in opt_diags)
    return f"{opt_cost}|{d_str}"

def solve_anisotropic_survey(article):
    data = article['attachments'][0]['json']
    base = data['base']
    pts = [tuple(p) for p in data['unlabelled']]
    pts_set = set(pts)
    target_sha = data.get('answer_sha256')

    scales_pos = list(range(2, 7))
    scales_all = scales_pos + [-s for s in scales_pos]
    for scales in (scales_pos, scales_all):
        for swap in (False, True):
            for sx in scales:
                for sy in scales:
                    mapped = []
                    for lbl, x, y in base:
                        nx, ny = (y, x) if swap else (x, y)
                        mapped.append((lbl, sx * nx, sy * ny))
                    votes = Counter()
                    for _, mx, my in mapped:
                        for px, py in pts:
                            votes[(px - mx, py - my)] += 1
                    (tx, ty), cnt = votes.most_common(1)[0]
                    if cnt >= 20:
                        matched = sorted(lbl for lbl, mx, my in mapped if (mx + tx, my + ty) in pts_set)
                        ans = ','.join(matched)
                        if not target_sha or hashlib.sha256(ans.encode()).hexdigest() == target_sha:
                            return ans
    raise ValueError("Anisotropic Survey failed")

def solve_circular_bloom(article):
    short_d, pair_d = None, None
    for att in article['attachments']:
        if 'short' in att['name']:
            short_d = att['json']
        else:
            pair_d = att['json']
    L = short_d['length']
    k = short_d['k']
    depth = short_d['nominal_depth']
    anchor = short_d['anchor']
    reads = short_d['reads']
    bridges = pair_d['bridges']

    comp = str.maketrans('ACGT', 'TGCA')
    def rc(s):
        return s.translate(comp)[::-1]
    def canon(s):
        r = rc(s)
        return s if s < r else r

    raw_cnt = Counter(canon(r) for r in reads)
    mult = {}
    for ck, cnt in raw_cnt.items():
        m = int(round(cnt / depth))
        if m > 0:
            mult[ck] = m
    assert sum(mult.values()) == L, f"Total k-mer multiplicity {sum(mult.values())} != {L}"

    # Build directed adjacency for (k-1)-mers using available k-mers (either strand of canonical k-mer)
    # Every k-mer e = u -> v uses 1 copy of canon(e)
    all_kmers = set()
    for ck in mult:
        all_kmers.add(ck)
        all_kmers.add(rc(ck))

    out_edges = defaultdict(list)
    for km in all_kmers:
        out_edges[km[:-1]].append(km)

    # Contract maximal non-branching paths (unitigs) when starting from a node with out_deg == 1 and in_deg == 1
    # Actually with L=742 and few repeats, we can simply step greedily whenever there is only 1 available next k-mer!
    # Branch ONLY when a (k-1)-mer has >= 2 available outgoing k-mers!
    rem = dict(mult)
    rem[canon(anchor)] -= 1

    # Helper to check bridges on a candidate circular string of length L
    def check_bridges(seq):
        dbl = seq + seq
        for br in bridges:
            l1, r1, d = br['left'], br['right'], br['start_distance']
            l2, r2 = rc(r1), rc(l1)
            ok = False
            for a, b in [(l1, r1), (l2, r2)]:
                pos = 0
                while True:
                    idx = dbl.find(a, pos, L + len(a) - 1)
                    if idx == -1 or idx >= L: break
                    if dbl[idx + d : idx + d + len(b)] == b:
                        ok = True; break
                    pos = idx + 1
                if ok: break
            if not ok:
                return False
        return True

    # Recursive DFS with forced-path compression!
    solutions = []
    target_start = anchor[:-1]

    def dfs(cur_kmer, chars_so_far, steps_left):
        if solutions:
            return
        # Follow forced single-choice steps iteratively
        used_stack = []
        added_chars = []
        while steps_left > 0:
            u = cur_kmer[1:]
            # Available outgoing k-mers
            cands = [km for km in out_edges[u] if rem.get(canon(km), 0) > 0]
            if not cands:
                # Undo and backtrack
                for ck in used_stack: rem[ck] += 1
                return
            if len(cands) == 1:
                km = cands[0]
                ck = canon(km)
                rem[ck] -= 1
                used_stack.append(ck)
                added_chars.append(km[-1])
                cur_kmer = km
                steps_left -= 1
            else:
                # Branch!
                for km in cands:
                    ck = canon(km)
                    rem[ck] -= 1
                    dfs(km, chars_so_far + added_chars + [km[-1]], steps_left - 1)
                    rem[ck] += 1
                    if solutions:
                        break
                for ck in used_stack: rem[ck] += 1
                return
        # steps_left == 0: check closure! cur_kmer[1:] must equal anchor[:-1]
        if cur_kmer[1:] == target_start:
            # Reconstruct circular string of length L starting with anchor
            # chars_so_far + added_chars has L - 1 characters appended after anchor (so total k + L - 1, first L chars are the circle)
            full = anchor + ''.join(chars_so_far) + ''.join(added_chars)
            seq = full[:L]
            if full[L:] == anchor[:-1] and check_bridges(seq):
                solutions.append(seq)
        for ck in used_stack: rem[ck] += 1

    dfs(anchor, [], L - 1)
    assert len(solutions) == 1, f"Circular Bloom found {len(solutions)} solutions"
    return solutions[0]

def solve_perspective_survey(article):
    from fractions import Fraction
    data = article['attachments'][0]['json']
    ctrl = [(r[0], r[1], Fraction(r[2]), Fraction(r[3])) for r in data['control']]
    photo = (Fraction(data['photograph'][0]), Fraction(data['photograph'][1]))
    target_sha = data.get('answer_sha256')
    # Check denominator constant from prompt (default 101)
    m = re.search(r'constant\s+(\d+)', article['prompt'].lower())
    C = Fraction(int(m.group(1))) if m else Fraction(101)

    def eval_h(w, x, y):
        a, b, c, d, e, f, g, h = w
        den = g * x + h * y + C
        if den == 0: return None
        return ((a * x + b * y + c) / den, (d * x + e * y + f) / den)

    rng = random.Random(99)
    # Build float arrays for fast RANSAC, then verify with exact Fraction
    A_all = []
    B_all = []
    for x, y, u, v in ctrl:
        uf, vf = float(u), float(v)
        A_all.append([x, y, 1.0, 0, 0, 0, -uf * x, -uf * y])
        B_all.append(float(C) * uf)
        A_all.append([0, 0, 0, x, y, 1.0, -vf * x, -vf * y])
        B_all.append(float(C) * vf)
    A_all = np.array(A_all)
    B_all = np.array(B_all)

    def solve_exact_4(idxs):
        # Solve 8x8 linear system over Fraction
        M = []
        for idx in idxs:
            x, y, u, v = ctrl[idx]
            M.append([Fraction(x), Fraction(y), Fraction(1), Fraction(0), Fraction(0), Fraction(0), -u * x, -u * y, C * u])
            M.append([Fraction(0), Fraction(0), Fraction(0), Fraction(x), Fraction(y), Fraction(1), -v * x, -v * y, C * v])
        for col in range(8):
            piv = next((r for r in range(col, 8) if M[r][col] != 0), None)
            if piv is None: return None
            M[col], M[piv] = M[piv], M[col]
            pv = M[col][col]
            M[col] = [val / pv for val in M[col]]
            for r in range(8):
                if r != col and M[r][col] != 0:
                    fac = M[r][col]
                    M[r] = [M[r][c] - fac * M[col][c] for c in range(9)]
        return [M[r][8] for r in range(8)]

    best_w = None
    for _ in range(500):
        idxs = rng.sample(range(len(ctrl)), 4)
        rows = [2*i for i in idxs] + [2*i+1 for i in idxs]
        if abs(np.linalg.det(A_all[rows])) < 1e-6:
            continue
        wf = np.linalg.solve(A_all[rows], B_all[rows])
        # Quick float inlier count
        errs = np.abs(A_all @ wf - B_all)
        inliers = sum(1 for i in range(len(ctrl)) if errs[2*i] < 1e-4 and errs[2*i+1] < 1e-4)
        if inliers >= len(ctrl) - 5:
            w = solve_exact_4(idxs)
            if w is not None:
                ex_inliers = sum(1 for x, y, u, v in ctrl if eval_h(w, x, y) == (u, v))
                if ex_inliers >= len(ctrl) - 5:
                    best_w = w
                    break
    assert best_w is not None, "Perspective Survey RANSAC failed"
    for x in range(1, 12):
        for y in range(1, 12):
            if eval_h(best_w, x, y) == photo:
                ans = f"{x},{y}"
                if not target_sha or hashlib.sha256(ans.encode()).hexdigest() == target_sha:
                    return ans
    raise ValueError("Perspective Survey: no source coord matched photograph")

def solve_road_time_audit(article):
    from scipy.optimize import linprog
    data = article['attachments'][0]['json']
    edges = data['edges']
    itins = data['itineraries']
    target_sha = data.get('answer_sha256')
    ne = len(edges)
    ni = len(itins)
    eidx = {}
    for i, (u, v) in enumerate(edges):
        eidx[(u, v)] = i
        eidx[(v, u)] = i

    X = np.zeros((ni, ne), dtype=float)
    Y = np.zeros(ni, dtype=float)
    for r, (path, tot) in enumerate(itins):
        for a, b in zip(path, path[1:]):
            X[r, eidx[(a, b)]] += 1
        Y[r] = tot

    # L1 regression LP
    c = np.concatenate([np.zeros(ne), np.ones(ni)])
    A_ub = np.vstack([
        np.hstack([X, -np.eye(ni)]),
        np.hstack([-X, -np.eye(ni)]),
    ])
    b_ub = np.concatenate([Y, -Y])
    bounds = [(2, 41)] * ne + [(0, None)] * ni
    res = linprog(c, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method='highs')
    assert res.success
    w = np.round(res.x[:ne]).astype(int)
    ans = ','.join(map(str, w))
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha, f"Road Time Audit SHA mismatch: {ans}"
    return ans

def solve_fragmented_seating(article):
    data = article['attachments'][0]['json']
    names = data['names']
    n = len(names)
    idx = {nm: i for i, nm in enumerate(names)}
    adj = defaultdict(list)
    for c in data['constraints']:
        a, b = idx[c['a']], idx[c['b']]
        kind, val = c['kind'], c['value']
        adj[a].append((b, kind, val, True))
        adj[b].append((a, kind, val, False))

    # Order variables by highest constraint degree
    order = sorted(range(n), key=lambda i: len(adj[i]), reverse=True)
    pos = [-1] * n
    used = [False] * n

    def check(u, pu):
        for v, kind, val, is_ab in adj[u]:
            pv = pos[v]
            if pv == -1: continue
            pa, pb = (pu, pv) if is_ab else (pv, pu)
            if kind == 'distance':
                if abs(pa - pb) != val: return False
            elif kind == 'before':
                if not (pa < pb): return False
            elif kind == 'parity':
                if (abs(pa - pb) % 2) != val: return False
            elif kind == 'gap':
                if abs(pa - pb) < val: return False
            else:
                raise ValueError(f"Unknown constraint kind: {kind}")
        return True

    def bt(step):
        if step == n:
            return True
        u = order[step]
        for p in range(n):
            if not used[p] and check(u, p):
                pos[u] = p; used[p] = True
                if bt(step + 1):
                    return True
                pos[u] = -1; used[p] = False
        return False

    assert bt(0), "Fragmented Seating failed"
    slots = [None] * n
    for i, p in enumerate(pos):
        slots[p] = names[i]
    return ','.join(slots)

def solve_sequence_alignment(article):
    data = article['attachments'][0]['json']
    A = data['first']
    B = data['second']
    sub = data['substitution']
    dele = data['deletion']
    ins = data['insertion']
    n, m = len(A), len(B)

    INF = 10**18
    dp = [[INF] * (m + 1) for _ in range(n + 1)]
    dp[n][m] = 0
    for i in range(n - 1, -1, -1):
        dp[i][m] = dele[A[i]] + dp[i + 1][m]
    for j in range(m - 1, -1, -1):
        dp[n][j] = ins[B[j]] + dp[n][j + 1]
    for i in range(n - 1, -1, -1):
        ai = A[i]
        da = dele[ai]
        sub_ai = sub[ai]
        row = dp[i]
        nrow = dp[i + 1]
        for j in range(m - 1, -1, -1):
            c_d = da + nrow[j]
            c_i = ins[B[j]] + row[j + 1]
            c_m = sub_ai[B[j]] + nrow[j + 1]
            row[j] = min(c_d, c_i, c_m)

    # Greedy lex-smallest ops ('D' < 'I' < 'M')
    ops = []
    i, j = 0, 0
    while i < n or j < m:
        cur = dp[i][j]
        if i < n and dele[A[i]] + dp[i + 1][j] == cur:
            ops.append('D'); i += 1
        elif j < m and ins[B[j]] + dp[i][j + 1] == cur:
            ops.append('I'); j += 1
        else:
            ops.append('M'); i += 1; j += 1
    return f"{dp[0][0]}|{''.join(ops)}"

def solve_scarred_inscription(article):
    data = article['attachments'][0]['json']
    L = data['original_length']
    alpha = data['alphabet']
    records = sorted(data['records'], key=lambda r: r['index'])

    def edit_dist_le2(a, b):
        # Fast exact edit distance
        la, lb = len(a), len(b)
        if abs(la - lb) > 2: return 3
        prev = list(range(lb + 1))
        for i in range(1, la + 1):
            cur = [i] + [0] * lb
            ai = a[i - 1]
            for j in range(1, lb + 1):
                cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (0 if ai == b[j - 1] else 1))
            prev = cur
        return prev[lb]

    def align_copy_to_ref(ref, copy):
        # Map each ref position i to the aligned char in copy (or None if deleted)
        n, m = len(ref), len(copy)
        dp = [[0] * (m + 1) for _ in range(n + 1)]
        for i in range(n + 1): dp[i][0] = i
        for j in range(m + 1): dp[0][j] = j
        for i in range(1, n + 1):
            for j in range(1, m + 1):
                dp[i][j] = min(dp[i-1][j] + 1, dp[i][j-1] + 1, dp[i-1][j-1] + (0 if ref[i-1] == copy[j-1] else 1))
        res = [None] * n
        i, j = n, m
        while i > 0 or j > 0:
            if i > 0 and j > 0 and dp[i][j] == dp[i-1][j-1] + (0 if ref[i-1] == copy[j-1] else 1):
                res[i - 1] = copy[j - 1]
                i -= 1; j -= 1
            elif i > 0 and dp[i][j] == dp[i-1][j] + 1:
                res[i - 1] = None
                i -= 1
            else:
                j -= 1
        return res

    out_parts = []
    for rec in records:
        copies = rec['copies']
        target_crc = rec['crc32']

        def is_valid(s):
            return (zlib.crc32(s.encode('ascii')) & 0xffffffff) == target_crc and all(edit_dist_le2(s, cp) <= 2 for cp in copies)

        found = None
        # Pick a copy of length L+1: deleting 1 char + substituting 1 char is guaranteed to hit the exact original!
        ins_copies = [cp for cp in copies if len(cp) == L + 1]
        if ins_copies:
            cp0 = ins_copies[0]
            seen_base = set()
            for d in range(L + 1):
                base = cp0[:d] + cp0[d+1:]
                if base in seen_base: continue
                seen_base.add(base)
                if is_valid(base):
                    found = base; break
                for k in range(L):
                    orig_ch = base[k]
                    pre, suf = base[:k], base[k+1:]
                    for ch in alpha:
                        if ch == orig_ch: continue
                        cand = pre + ch + suf
                        if (zlib.crc32(cand.encode('ascii')) & 0xffffffff) == target_crc:
                            if all(edit_dist_le2(cand, cp) <= 2 for cp in copies):
                                found = cand; break
                    if found: break
                if found: break
        else:
            # All copies are length L-1: take cp0, find which index has a deletion by aligning with cp1..
            cp0 = copies[0]
            for pos in range(L):
                for ins_ch in alpha:
                    base = cp0[:pos] + ins_ch + cp0[pos:]
                    if (zlib.crc32(base.encode('ascii')) & 0xffffffff) == target_crc and all(edit_dist_le2(base, cp) <= 2 for cp in copies):
                        found = base; break
                    # Check if base is close to all copies (edit_dist <= 3) before trying 1-sub
                    if all(edit_dist_le2(base, cp) <= 3 for cp in copies[:3]):
                        for k in range(L):
                            pre, suf = base[:k], base[k+1:]
                            for ch in alpha:
                                cand = pre + ch + suf
                                if (zlib.crc32(cand.encode('ascii')) & 0xffffffff) == target_crc and all(edit_dist_le2(cand, cp) <= 2 for cp in copies):
                                    found = cand; break
                            if found: break
                    if found: break
                if found: break
        assert found is not None, f"Scarred Inscription failed for index {rec['index']}"
        out_parts.append(found)
    return ''.join(out_parts)

def solve_serial_operators(article):
    data = article['attachments'][0]['json']
    p = data['p']
    probes = data['probes']
    prog = data['program']
    term = data['terminal']
    target_sha = data.get('answer_sha256')

    by_op = defaultdict(list)
    for op, x, y in probes:
        by_op[op].append((x, y))

    ops = {}
    for op, pts in by_op.items():
        # Majority vote over pairs of probes (handles both clean and noisy probes)
        votes = Counter()
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[j]
                if x1 == x2: continue
                a = ((y1 - y2) * pow((x1 - x2) % p, -1, p)) % p
                b = (y1 - a * x1) % p
                votes[(a, b)] += 1
        (a, b), _ = votes.most_common(1)[0]
        ops[op] = (a, b)

    # Try reversing program (and forward just in case)
    cur = term
    for op in reversed(prog):
        a, b = ops[op]
        cur = ((cur - b) * pow(a, -1, p)) % p
    ans = str(cur)
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_oblique_datum(article):
    data = article['attachments'][0]['json']
    cals = data['calibration'] # [id, frame, u, v, gx, gy]
    ranges = data['ranges']    # [id, frame, u, v, r2]
    target_sha = data.get('answer_sha256')

    by_frame = defaultdict(list)
    for row in cals:
        by_frame[row[1]].append(row)

    rng = random.Random(314)
    maps = {}
    bad_cal_ids = []
    for fid, rows in by_frame.items():
        n = len(rows)
        U = np.array([[r[2], r[3], 1] for r in rows], dtype=float)
        GX = np.array([r[4] for r in rows], dtype=float)
        GY = np.array([r[5] for r in rows], dtype=float)
        best = (0, None)
        for _ in range(500):
            idxs = rng.sample(range(n), 3)
            A = U[idxs]
            if abs(np.linalg.det(A)) < 1e-6: continue
            wx = np.linalg.solve(A, GX[idxs])
            wy = np.linalg.solve(A, GY[idxs])
            wxi = np.round(wx).astype(int)
            wyi = np.round(wy).astype(int)
            if np.max(np.abs(wx - wxi)) > 1e-4 or np.max(np.abs(wy - wyi)) > 1e-4:
                continue
            if wxi[0]*wyi[1] - wxi[1]*wyi[0] == 0:
                continue
            px = np.round(U @ wxi).astype(int)
            py = np.round(U @ wyi).astype(int)
            cnt = sum(1 for k in range(n) if px[k] == rows[k][4] and py[k] == rows[k][5])
            if cnt > best[0]:
                best = (cnt, (tuple(int(v) for v in wxi), tuple(int(v) for v in wyi)))
                if cnt >= 13: break
        assert best[0] >= 13, f"Frame {fid} failed: best={best[0]}"
        (a, b, c), (d, e, f) = best[1]
        maps[fid] = (a, b, c, d, e, f)
        for r in rows:
            cid, _, u, v, gx, gy = r
            if a*u + b*v + c != gx or d*u + e*v + f != gy:
                bad_cal_ids.append(cid)

    # Transform all range stations to global coords
    granges = []
    for rid, fid, u, v, r2 in ranges:
        a, b, c, d, e, f = maps[fid]
        granges.append((rid, a*u + b*v + c, d*u + e*v + f, r2))

    # RANSAC 3 ranges to find beacon with max support (24 vs 20)
    best_beacon = (0, None)
    nr = len(granges)
    for _ in range(3000):
        i0, i1, i2 = rng.sample(range(nr), 3)
        _, x0, y0, r0 = granges[i0]
        _, x1, y1, r1 = granges[i1]
        _, x2, y2, r2 = granges[i2]
        A = np.array([[2*(x1 - x0), 2*(y1 - y0)], [2*(x2 - x0), 2*(y2 - y0)]], dtype=float)
        if abs(np.linalg.det(A)) < 1e-6: continue
        rhs = np.array([
            x1*x1 + y1*y1 - r1 - (x0*x0 + y0*y0 - r0),
            x2*x2 + y2*y2 - r2 - (x0*x0 + y0*y0 - r0),
        ], dtype=float)
        sol = np.linalg.solve(A, rhs)
        tx, ty = int(round(sol[0])), int(round(sol[1]))
        if abs(sol[0] - tx) > 1e-3 or abs(sol[1] - ty) > 1e-3: continue
        cnt = sum(1 for _, gx, gy, rr in granges if (tx - gx)**2 + (ty - gy)**2 == rr)
        if cnt > best_beacon[0]:
            best_beacon = (cnt, (tx, ty))
            if cnt >= 24:
                break
    assert best_beacon[0] >= 24, f"Oblique Datum beacon failed: best={best_beacon}"
    tx, ty = best_beacon[1]
    bad_range_ids = sorted(rid for rid, gx, gy, rr in granges if (tx - gx)**2 + (ty - gy)**2 != rr)
    ans = f"{tx},{ty}|{','.join(sorted(bad_cal_ids))}|{','.join(bad_range_ids)}"
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha, f"Oblique Datum SHA mismatch"
    return ans

def solve_copper_ledger(article):
    bal_d, clr_d, mer_d = None, None, None
    for att in article['attachments']:
        if 'balance' in att['name']: bal_d = att['json']
        elif 'clear' in att['name']: clr_d = att['json']
        elif 'merch' in att['name']: mer_d = att['json']

    # Clock offsets: raw - trusted per terminal (mode)
    by_term = defaultdict(list)
    for row in clr_d['clock_calibration']:
        by_term[row['terminal']].append(row['raw'] - row['trusted'])
    offsets = {t: Counter(vals).most_common(1)[0][0] for t, vals in by_term.items()}

    rates = clr_d['rates']
    def convert(amt, rate_id):
        n, d = rates[rate_id]
        return (2 * n * amt + d) // (2 * d)

    # Deduplicate by id
    def dedup(rows):
        seen = {}
        for r in rows:
            if r['id'] not in seen:
                seen[r['id']] = r
        return list(seen.values())

    events = dedup(mer_d['events'])
    refunds = dedup(mer_d['refunds'])
    credits = dedup(clr_d['credits'])

    # Group by (terminal, auth, rate, settled_minor)
    ev_grp = defaultdict(list)
    for ev in events:
        settled = convert(ev['minor'], ev['rate'])
        ev_grp[(ev['terminal'], ev['auth'], ev['rate'], settled)].append(ev)

    cr_grp = defaultdict(list)
    for cr in credits:
        ct = cr['raw_time'] - offsets[cr['terminal']]
        cr_grp[(cr['terminal'], cr['auth'], cr['rate'], cr['settled_minor'])].append((ct, cr))

    assert len(ev_grp) == len(cr_grp)
    pay_info = {} # payment_id -> (ev, cr, settled)
    for key, evs in ev_grp.items():
        crs = cr_grp[key]
        assert len(evs) == len(crs), f"Group size mismatch {key}: {len(evs)} vs {len(crs)}"
        evs_s = sorted(evs, key=lambda e: (e['time'], e['id']))
        crs_s = sorted(crs, key=lambda x: (x[0], x[1]['id']))
        for ev, (ct, cr) in zip(evs_s, crs_s):
            assert ct in (ev['time'], ev['time'] + 1), f"Timestamp mismatch {ev} vs {ct}"
            pay_info[ev['id']] = (ev, cr, key[3])

    bal = dict(bal_d['opening'])
    for ev, cr, settled in pay_info.values():
        bal[ev['source']] -= ev['minor']
        bal[cr['destination']] += settled

    for ref in refunds:
        ev, cr, _ = pay_info[ref['payment']]
        bal[ev['source']] += ref['minor']
        bal[cr['destination']] -= convert(ref['minor'], ev['rate'])

    diffs = []
    for acc in sorted(bal_d['reported_close']):
        rep = bal_d['reported_close'][acc]
        comp = bal[acc]
        if rep != comp:
            diffs.append(f"{acc}:{rep - comp}")
    assert len(diffs) == 11, f"Expected 11 balance diffs, got {len(diffs)}"
    return ','.join(diffs)

def solve_erased_stripes(article):
    card = None
    stripes = defaultdict(dict)
    for att in article['attachments']:
        if att['name'].endswith('.json'):
            card = att['json']
        elif att['name'].startswith('shards/'):
            raw = base64.b64decode(att['base64'])
            crc = struct.unpack('>I', raw[-4:])[0]
            assert (zlib.crc32(raw[:-4]) & 0xffffffff) == crc
            st = struct.unpack('>H', raw[:2])[0]
            lane = raw[2]
            blk = raw[3:-4]
            stripes[st][lane] = blk

    dl = card['data_lanes']
    blen = card['block_bytes']
    out = bytearray()
    for st in range(card['stripes']):
        lanes = stripes[st]
        missing = [l for l in range(dl + 1) if l not in lanes]
        assert len(missing) == 1
        ml = missing[0]
        if ml < dl:
            rec = bytearray(blen)
            for l, blk in lanes.items():
                for i in range(blen):
                    rec[i] ^= blk[i]
            lanes[ml] = bytes(rec)
        for l in range(dl):
            out.extend(lanes[l])

    stream = bytes(out[:card['size']])
    assert hashlib.sha256(stream).hexdigest() == card['archive_sha256']
    m = re.search(r'(\d+)\s+ASCII bytes at zero-based offset\s+(\d+)', article['prompt'])
    length, offset = int(m.group(1)), int(m.group(2))
    return stream[offset:offset+length].decode('ascii')

def solve_cold_constellation(article):
    from scipy.spatial import cKDTree
    cat_d, pl_d = None, None
    for att in article['attachments']:
        if 'catalog' in att['name']: cat_d = att['json']
        else: pl_d = att['json']
    stars = cat_d['stars'] # [id, x, y]
    star_by_id = {s[0]: np.array([s[1], s[2]], dtype=float) for s in stars}
    cand_ids = pl_d['possible_fiducial_ids']
    cand_pts = np.array([star_by_id[sid] for sid in cand_ids], dtype=float) # (60, 2)
    fids = np.array(pl_d['fiducials'], dtype=float) # (5, 2)
    dets = np.array(pl_d['detected_stars'], dtype=float)
    s_lo, s_hi = pl_d['scale_bounds']
    tol = pl_d['matching_tolerance']
    n_gen = pl_d['genuine_stars']

    # Complex representation for 2D similarity:
    # non-reflected: w = alpha * z + beta, where z = x + i*y
    # reflected across catalog y: z_ref = x - i*y, w = alpha * z_ref + beta
    f_c = fids[:, 0] + 1j * fids[:, 1]
    d_f01 = f_c[1] - f_c[0]
    norm_f01 = abs(d_f01)

    all_ids = [s[0] for s in stars]
    all_pts = np.array([[s[1], s[2]] for s in stars], dtype=float)
    det_tree = cKDTree(dets)

    def fit_sim(src_z, dst_w):
        # Least squares fit w = alpha * z + beta
        A = np.column_stack([src_z, np.ones(len(src_z))])
        sol, _, _, _ = np.linalg.lstsq(A, dst_w, rcond=None)
        return sol[0], sol[1]

    for reflect in (False, True):
        cand_z = cand_pts[:, 0] + (-1j if reflect else 1j) * cand_pts[:, 1]
        cand_tree_z = cKDTree(np.column_stack([cand_z.real, cand_z.imag]))
        nc = len(cand_ids)
        for i in range(nc):
            zi = cand_z[i]
            for j in range(nc):
                if i == j: continue
                dz = cand_z[j] - zi
                nz = abs(dz)
                if nz < 1e-6: continue
                sc = norm_f01 / nz
                if not (s_lo - 0.05 <= sc <= s_hi + 0.05):
                    continue
                alpha = d_f01 / dz
                beta = f_c[0] - alpha * zi
                # Map fids[2,3,4] back to catalog z
                inv_z = (f_c[2:] - beta) / alpha
                dists, idxs = cand_tree_z.query(np.column_stack([inv_z.real, inv_z.imag]))
                # Tolerance in catalog space is tol / sc + margin for 2-pt leverage
                if np.max(dists) * sc > tol * 3.0 + 5.0:
                    continue
                fid_idxs = [i, j] + [int(x) for x in idxs]
                if len(set(fid_idxs)) != 5:
                    continue
                # Refine similarity over all 5 fiducials
                alpha, beta = fit_sim(cand_z[fid_idxs], f_c)
                if not (s_lo <= abs(alpha) <= s_hi):
                    continue
                fid_err = np.abs(alpha * cand_z[fid_idxs] + beta - f_c)
                if np.max(fid_err) > tol + 1.0:
                    continue
                # Transform all catalog stars and match against detected_stars
                all_z = all_pts[:, 0] + (-1j if reflect else 1j) * all_pts[:, 1]
                mapped = alpha * all_z + beta
                mapped_xy = np.column_stack([mapped.real, mapped.imag])
                mdists, midxs = det_tree.query(mapped_xy)
                # Filter within tol + slight margin, refine transform, then check exact tol
                fid_id_set = set(cand_ids[idx] for idx in fid_idxs)
                matches = [(k, int(midxs[k]), float(mdists[k])) for k in range(len(all_ids)) if mdists[k] <= tol + 2.0 and all_ids[k] not in fid_id_set]
                if len(matches) >= n_gen - 2:
                    # Refine transform using fiducials + matched stars
                    src_comb = np.concatenate([cand_z[fid_idxs], all_z[[m[0] for m in matches]]])
                    dst_comb = np.concatenate([f_c, dets[[m[1] for m in matches], 0] + 1j * dets[[m[1] for m in matches], 1]])
                    alpha2, beta2 = fit_sim(src_comb, dst_comb)
                    mapped2 = alpha2 * all_z + beta2
                    mdists2, midxs2 = det_tree.query(np.column_stack([mapped2.real, mapped2.imag]))
                    final_stars = sorted(all_ids[k] for k in range(len(all_ids)) if mdists2[k] <= tol and all_ids[k] not in fid_id_set)
                    if len(final_stars) == n_gen:
                        final_fids = sorted(fid_id_set)
                        return f"{','.join(final_stars)}|{','.join(final_fids)}"
    raise ValueError("Cold Constellation failed")

def solve_feedback_alphabet(article):
    data = article['attachments'][0]['json']
    probes = data['probes'] # list of [m_list, c_list]
    target = data['target']
    target_sha = data.get('answer_sha256')
    p = 251

    # Find period in 5..10 and a in 0..250
    best = (0, None)
    for per in range(5, 11):
        # Quick check on a using i=1 across probes
        for a in range(p):
            # Check consistency of r_i = (c[i] - m[i] - a*c[i-1]) % p for i >= 1 grouped by i % per
            tot_agree = 0
            k_arr = [0] * per
            for r in range(per):
                vals = []
                for m_seq, c_seq in probes:
                    for i in range(1, len(m_seq)):
                        if i % per == r:
                            vals.append((c_seq[i] - m_seq[i] - a * c_seq[i - 1]) % p)
                val, cnt = Counter(vals).most_common(1)[0]
                k_arr[r] = val
                tot_agree += cnt
            total_eqs = sum(len(m_seq) - 1 for m_seq, _ in probes)
            if tot_agree >= total_eqs - 2:
                # Recover a*IV mod p from i=0 across probes
                aiv_vals = [(c_seq[0] - m_seq[0] - k_arr[0]) % p for m_seq, c_seq in probes]
                aiv, cnt0 = Counter(aiv_vals).most_common(1)[0]
                if cnt0 >= len(probes) - 1:
                    # Invert target
                    msg = []
                    prev_c = None
                    for i, ci in enumerate(target):
                        if i == 0:
                            mi = (ci - k_arr[0] - aiv) % p
                        else:
                            mi = (ci - k_arr[i % per] - a * prev_c) % p
                        msg.append(mi)
                        prev_c = ci
                    if all(32 <= b < 127 for b in msg):
                        ans = bytes(msg).decode('ascii')
                        if not target_sha or hashlib.sha256(ans.encode()).hexdigest() == target_sha:
                            return ans
    raise ValueError("Feedback Alphabet failed")

def solve_glass_orchard(article):
    from PIL import Image
    card = None
    plates = defaultdict(dict)
    for att in article['attachments']:
        if att['name'].endswith('.json'):
            card = att['json']
        elif att['name'].endswith('.bmp'):
            m = re.match(r'plate-(\d+)-(exposed|reference)\.bmp', att['name'])
            if m:
                idx, kind = int(m.group(1)), m.group(2)
                img = Image.open(io.BytesIO(base64.b64decode(att['base64'])))
                # Convert RGB -> BGR numpy array (H, W, 3)
                plates[idx][kind] = np.array(img)[:, :, ::-1]

    f_bgrs = [np.array(c, dtype=np.uint8) for c in card['fiducial_bgr']]
    frame_bytes = card['frame_bytes']
    comb_crc = card['combined_crc32']

    def find_fid_centers(arr, bgr):
        mask = np.all(arr == bgr, axis=2)
        ys, xs = np.where(mask)
        if len(ys) == 0:
            return []
        # Cluster adjacent pixels into connected components and take integer centroids
        pts = set(zip(xs.tolist(), ys.tolist()))
        centers = []
        while pts:
            p = pts.pop()
            comp = [p]
            stack = [p]
            while stack:
                cx, cy = stack.pop()
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        nb = (cx + dx, cy + dy)
                        if nb in pts:
                            pts.remove(nb)
                            comp.append(nb)
                            stack.append(nb)
            mx = int(round(sum(x for x, _ in comp) / len(comp)))
            my = int(round(sum(y for _, y in comp) / len(comp)))
            centers.append((mx, my))
        return centers

    valid_frames = [] # list of (plate_idx, part_idx, msg_str)
    for pidx, d in sorted(plates.items()):
        ref = d['reference']
        exp = d['exposed']
        H, W, _ = ref.shape
        c0s = find_fid_centers(ref, f_bgrs[0])
        c1s = find_fid_centers(ref, f_bgrs[1])
        c2s = find_fid_centers(ref, f_bgrs[2])

        for p0x, p0y in c0s:
            for p1x, p1y in c1s:
                vx, vy = p1x - p0x, p1y - p0y
                # Axis-aligned non-zero basis vector
                if not ((vx == 0) ^ (vy == 0)): continue
                step = abs(vx) + abs(vy)
                if step == 0: continue
                for p2x, p2y in c2s:
                    wx, wy = p2x - p0x, p2y - p0y
                    # Equal length & perpendicular
                    if abs(wx) + abs(wy) != step or (vx * wx + vy * wy) != 0:
                        continue
                    # Check all logical cells (1..15, 1..15) in bounds
                    ok_bounds = True
                    for lx in (1, 15):
                        for ly in (1, 15):
                            px = p0x + lx * vx + ly * wx
                            py = p0y + lx * vy + ly * wy
                            if not (0 <= px < W and 0 <= py < H):
                                ok_bounds = False; break
                        if not ok_bounds: break
                    if not ok_bounds: continue

                    # Read bits for each c in {0, 1, 2} and both row-major orders just in case
                    for c_off in (0, 1, 2):
                        for order in ('yx', 'xy'):
                            bits = []
                            if order == 'yx':
                                coords_iter = [(lx, ly) for ly in range(1, 16) for lx in range(1, 16)]
                            else:
                                coords_iter = [(lx, ly) for lx in range(1, 16) for ly in range(1, 16)]
                            for lx, ly in coords_iter:
                                px = p0x + lx * vx + ly * wx
                                py = p0y + lx * vy + ly * wy
                                ch = (lx + 2 * ly + c_off) % 3
                                bit = (int(exp[py, px, ch]) ^ int(ref[py, px, ch])) & 1
                                bits.append(bit)
                            bs = bytearray()
                            for bi in range(0, frame_bytes * 8, 8):
                                val = 0
                                for b in bits[bi:bi+8]:
                                    val = (val << 1) | b
                                bs.append(val)
                            part_idx = bs[0]
                            mlen = bs[1]
                            if part_idx in (0, 1, 2) and mlen == 20:
                                crc = struct.unpack('>I', bytes(bs[22:26]))[0]
                                if (zlib.crc32(bytes(bs[:22])) & 0xffffffff) == crc:
                                    msg = bytes(bs[2:22]).decode('ascii')
                                    valid_frames.append((pidx, part_idx, msg))

    by_part = defaultdict(set)
    for _, part_idx, msg in valid_frames:
        by_part[part_idx].add(msg)
    for m0 in by_part[0]:
        for m1 in by_part[1]:
            for m2 in by_part[2]:
                comb = m0 + m1 + m2
                if (zlib.crc32(comb.encode('ascii')) & 0xffffffff) == comb_crc:
                    return comb
    raise ValueError(f"Glass Orchard failed: {dict(by_part)}")

def solve_coupled_placement(article):
    data = article['attachments'][0]['json']
    D = data['distance']
    P = data['placement']
    I = data['interaction']
    n = len(P)

    # Kaufman-Broeckx MILP linearization for QAP:
    # Binary x[i, s] for allowed (i, s); continuous w[i, s] >= 0 representing x[i,s] * sum_{j!=i, t} I[i][j]*D[s][t]*x[j,t]
    allowed = [(i, s) for i in range(n) for s in range(n) if P[i][s] is not None]
    pair_idx = {p: k for k, p in enumerate(allowed)}
    m = len(allowed)
    # Total vars: m binary (0..m-1) + m continuous (m..2m-1)
    nvars = 2 * m
    c_vec = np.zeros(nvars)
    for k, (i, s) in enumerate(allowed):
        c_vec[k] = P[i][s]
        c_vec[m + k] = 0.5  # each unordered pair counted twice in sum_{i,s} w[i,s]

    rows_A, lb, ub = [], [], []
    # 1. Each instrument assigned to 1 site
    for i in range(n):
        row = np.zeros(nvars)
        for s in range(n):
            if (i, s) in pair_idx:
                row[pair_idx[(i, s)]] = 1.0
        rows_A.append(row); lb.append(1.0); ub.append(1.0)
    # 2. Each site assigned to 1 instrument
    for s in range(n):
        row = np.zeros(nvars)
        for i in range(n):
            if (i, s) in pair_idx:
                row[pair_idx[(i, s)]] = 1.0
        rows_A.append(row); lb.append(1.0); ub.append(1.0)
    # 3. Linearization: w[i,s] - sum_{j!=i,t} I[i][j]*D[s][t]*x[j,t] - M[i,s]*x[i,s] >= -M[i,s]
    # Tight M[i,s] = sum_{j!=i} I[i][j] * max_{t allowed for j, t!=s} D[s][t]
    for k, (i, s) in enumerate(allowed):
        M_is = 0.0
        row = np.zeros(nvars)
        row[m + k] = 1.0
        for j in range(n):
            if j == i or I[i][j] == 0: continue
            max_d = 0
            for t in range(n):
                if t != s and (j, t) in pair_idx:
                    coef = I[i][j] * D[s][t]
                    row[pair_idx[(j, t)]] = -float(coef)
                    if coef > max_d: max_d = coef
            M_is += max_d
        row[k] = -M_is
        rows_A.append(row); lb.append(-M_is); ub.append(np.inf)

    integrality = np.array([1]*m + [0]*m)
    lo = np.zeros(nvars)
    hi = np.array([1.0]*m + [np.inf]*m)
    res = milp(c=c_vec, integrality=integrality, bounds=Bounds(lo, hi), constraints=LinearConstraint(np.array(rows_A), lb, ub))
    assert res.success, f"Coupled Placement MILP failed: {res.message}"

    assign = [-1] * n
    for k, (i, s) in enumerate(allowed):
        if res.x[k] > 0.5:
            assign[i] = s
    # Compute exact integer cost
    cost = sum(P[i][assign[i]] for i in range(n))
    for i in range(n):
        for j in range(i + 1, n):
            cost += I[i][j] * D[assign[i]][assign[j]]
    return f"{','.join(map(str, assign))}|{cost}"

def solve_drifted_public_clocks(article):
    from fractions import Fraction
    data = article['attachments'][0]['json']
    ties = data['tie_points'] # [ch, t, y]
    targets = data['targets'] # [ch, y]
    target_sha = data.get('answer_sha256')

    by_ch = defaultdict(list)
    for ch, t, y in ties:
        by_ch[ch].append((t, y))

    rng = random.Random(2026)
    quads = {}
    for ch, pts in by_ch.items():
        n = len(pts)
        best = (0, None)
        for _ in range(500):
            (t0, y0), (t1, y1), (t2, y2) = rng.sample(pts, 3)
            if len({t0, t1, t2}) < 3: continue
            # Exact divided differences for quadratic through 3 points
            d01 = Fraction(y1 - y0, t1 - t0)
            d12 = Fraction(y2 - y1, t2 - t1)
            a = (d12 - d01) / (t2 - t0)
            if a.denominator != 1 or a.numerator <= 0:
                continue
            ai = a.numerator
            b_f = d01 - ai * (t0 + t1)
            if b_f.denominator != 1: continue
            bi = b_f.numerator
            ci = y0 - ai * t0 * t0 - bi * t0
            cnt = sum(1 for t, y in pts if ai*t*t + bi*t + ci == y)
            if cnt > best[0]:
                best = (cnt, (ai, bi, ci))
                if cnt >= max(4, n // 2 + 2):
                    break
        assert best[1] is not None, f"Failed quadratic for channel {ch}"
        quads[ch] = best[1]

    res = []
    for ch, y in targets:
        a, b, c = quads[ch]
        disc = b * b - 4 * a * (c - y)
        assert disc >= 0
        sq = math.isqrt(disc)
        assert sq * sq == disc
        cands = []
        for num in (-b + sq, -b - sq):
            if num % (2 * a) == 0:
                t = num // (2 * a)
                if 0 <= t < 100000:
                    cands.append(t)
        assert len(cands) == 1, f"Target ({ch}, {y}) cands={cands}"
        res.append(str(cands[0]))
    ans = ','.join(res)
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_latent_channel(article):
    data = article['attachments'][0]['json']
    states = data['states']
    S = len(states)
    tr = data['transition_cost']
    em = data['emission_cost']
    start = data['start']
    term = data['terminal']
    obs = data['observations']
    T = len(obs)

    INF = 10**18
    # dp[i][prev] = min cost from obs i..T-1 given predecessor state prev, ending at term
    dp = [[INF] * S for _ in range(T + 1)]
    for prev in range(S):
        dp[T - 1][prev] = tr[prev][term] + em[term][obs[T - 1]]
    for i in range(T - 2, -1, -1):
        oi = obs[i]
        nxt = dp[i + 1]
        cur = dp[i]
        for prev in range(S):
            tr_p = tr[prev]
            best = INF
            for j in range(S):
                val = tr_p[j] + em[j][oi] + nxt[j]
                if val < best:
                    best = val
            cur[prev] = best

    opt = dp[0][start]
    # Reconstruct lex-smallest state sequence (order j by states[j])
    j_order = sorted(range(S), key=lambda j: states[j])
    path = []
    prev = start
    for i in range(T - 1):
        oi = obs[i]
        for j in j_order:
            if tr[prev][j] + em[j][oi] + dp[i + 1][j] == dp[i][prev]:
                path.append(states[j])
                prev = j
                break
    path.append(states[term])
    return f"{opt}|{''.join(path)}"

def solve_black_pendulum(article):
    data = article['attachments'][0]['json']
    imp = data['impulses']
    T = len(imp)
    xf = data['final_position']
    vf_lo, vf_hi = data['final_velocity_bounds']
    ix_lo, ix_hi = data['initial_x_bounds']
    iv_lo, iv_hi = data['initial_v_bounds']
    d_lo, d_hi = data['divisors']
    k_lo, k_hi = data['clock_shifts']
    gains = data['gain_options']
    b_lo, b_hi = data['bias_bounds']
    corrupt_n = data['corrupt_count']
    readings = data['readings']
    expected_good = len(readings) - corrupt_n

    vfs = np.arange(vf_lo, vf_hi + 1, dtype=np.int64)
    n_vf = len(vfs)

    for d in range(d_lo, d_hi + 1):
        # Vectorized backward simulation from (xf, vfs) across all T ticks
        x = np.full(n_vf, xf, dtype=np.int64)
        v = vfs.copy()
        # Store x_after_tick[t] for t = 0..T-1 (Wait: after tick T-1, x is xf; after tick t, x is x_hist[t])
        # Let's check: forward is:
        #   before tick 0: (x0, v0)
        #   on tick t (0..T-1): v = v + imp[t] - floor(x/d); x = x + v;  -> state after tick t is (x_{t+1}, v_{t+1})
        #   so after tick T-1, state is (x_T, v_T) = (xf, vf).
        # Let's store x_states[t] = x after tick t-1 (so x_states[0] = x0, x_states[T] = xf).
        # Wait: is "measures physical tick t+k" 0-based (after tick t+k -> x_states[t+k+1]) or 1-based (x_states[t+k])?
        # Let's check both off in (0, 1) once we filter by initial_x and initial_v!
        for t in range(T - 1, -1, -1):
            x_prev = x - v
            v_prev = v - imp[t] + (x_prev // d) # Python/NumPy floor division!
            x, v = x_prev, v_prev
        valid = np.where((x >= ix_lo) & (x <= ix_hi) & (v >= iv_lo) & (v <= iv_hi))[0]
        for vi in valid:
            x0, v0, vf = int(x[vi]), int(v[vi]), int(vfs[vi])
            # Re-simulate forward cleanly to record all x_states[0..T]
            xs = [x0]
            cx, cv = x0, v0
            for t in range(T):
                cv = cv + imp[t] - (cx // d)
                cx = cx + cv
                xs.append(cx)
            assert cx == xf and cv == vf
            # Check readings: "samples positions after updates; record labeled t measures physical tick t+k"
            # Try both xs[tick + k + 1] (0-based tick) and xs[tick + k] (1-based tick)
            for idx_off in (1, 0):
                for k in range(k_lo, k_hi + 1):
                    # Check bounds of tick + k + idx_off
                    if any(not (0 <= r['tick'] + k + idx_off <= T) for r in readings):
                        continue
                    for g in gains:
                        biases = [r['sensor'] - g * xs[r['tick'] + k + idx_off] for r in readings]
                        bc, cnt = Counter(biases).most_common(1)[0]
                        if cnt == expected_good and b_lo <= bc <= b_hi:
                            bad_ticks = sorted(r['tick'] for r, b in zip(readings, biases) if b != bc)
                            return f"{x0},{v0},{d},{vf},{k},{g},{bc}|{','.join(map(str, bad_ticks))}"
    raise ValueError("Black Pendulum failed")

def solve_serpentine_film(article):
    data = article['attachments'][0]['json']
    W = data['width']
    rows = data['rows']
    indices = data['indices']
    alpha = data['alphabet']
    target_sha = data.get('answer_sha256')

    grid = [None] * len(rows)
    for y, pixels, mask_xor in rows:
        mask = mask_xor ^ 17
        vals = [px ^ mask for px in pixels]
        if y % 2 == 1:
            vals = vals[::-1]
        grid[y] = vals
    flat = [v for row in grid for v in row]
    ans = ''.join(alpha[flat[idx]] for idx in indices)
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha, f"Serpentine Film SHA mismatch: {ans}"
    return ans

def solve_red_dispatch(article):
    data = article['attachments'][0]['json']
    jobs = data['jobs']
    crews = data['crews']
    fees = data['fees']
    init_tr = data['initial_travel']
    tr_time = data['transfer_time']
    tr_fee = data['transfer_fee']
    tr_chg = data['travel_charge']
    nc = len(crews)
    nj = len(jobs)

    # Enumerate all feasible (crew_idx, j1, j2, cost, rig_times_set)
    vars_list = []
    all_rig_times = set()
    for c in range(nc):
        rdy = crews[c]['ready']
        for j1 in range(nj):
            if fees[c][j1] is None: continue
            s1 = max(jobs[j1]['earliest'], rdy + init_tr[c][j1])
            f1 = s1 + jobs[j1]['duration']
            if f1 > jobs[j1]['latest_finish']: continue
            rig1 = set(range(s1, f1)) if jobs[j1]['equipment'] else set()
            for j2 in range(nj):
                if j2 == j1 or fees[c][j2] is None: continue
                s2 = max(jobs[j2]['earliest'], f1 + tr_time[j1][j2])
                f2 = s2 + jobs[j2]['duration']
                if f2 > jobs[j2]['latest_finish']: continue
                rig2 = set(range(s2, f2)) if jobs[j2]['equipment'] else set()
                if rig1 & rig2: continue
                rig = rig1 | rig2
                cost = fees[c][j1] + fees[c][j2] + tr_fee[j1][j2] + init_tr[c][j1] * tr_chg
                vars_list.append((c, j1, j2, cost, rig))
                all_rig_times.update(rig)

    nv = len(vars_list)
    c_vec = np.array([v[3] for v in vars_list], dtype=float)
    rows_A, lb, ub = [], [], []
    # 1. Each crew gets 1 pair
    for c in range(nc):
        row = np.zeros(nv)
        for k, v in enumerate(vars_list):
            if v[0] == c: row[k] = 1.0
        rows_A.append(row); lb.append(1.0); ub.append(1.0)
    # 2. Each job used once
    for j in range(nj):
        row = np.zeros(nv)
        for k, v in enumerate(vars_list):
            if v[1] == j or v[2] == j: row[k] = 1.0
        rows_A.append(row); lb.append(1.0); ub.append(1.0)
    # 3. Each rig time used at most once
    for t in sorted(all_rig_times):
        row = np.zeros(nv)
        for k, v in enumerate(vars_list):
            if t in v[4]: row[k] = 1.0
        rows_A.append(row); lb.append(0.0); ub.append(1.0)

    res = milp(c=c_vec, integrality=np.ones(nv), bounds=Bounds(0, 1), constraints=LinearConstraint(np.array(rows_A), lb, ub))
    assert res.success, f"Red Dispatch MILP failed: {res.message}"
    opt_cost = int(round(res.fun))

    # Lexicographic tie-breaking in crew ID order (crews sorted by id)
    rows_A.append(c_vec); lb.append(opt_cost); ub.append(opt_cost)
    crew_order = sorted(range(nc), key=lambda c: crews[c]['id'])
    # Order job pairs lexicographically by (jobs[j1]['id'], jobs[j2]['id'])
    job_rank = {j: r for r, j in enumerate(sorted(range(nj), key=lambda j: jobs[j]['id']))}
    chosen = {}
    for c in crew_order:
        obj = np.zeros(nv)
        for k, v in enumerate(vars_list):
            if v[0] == c:
                obj[k] = job_rank[v[1]] * nj + job_rank[v[2]]
        r = milp(c=obj, integrality=np.ones(nv), bounds=Bounds(0, 1), constraints=LinearConstraint(np.array(rows_A), lb, ub))
        assert r.success
        # Find chosen var for crew c
        sel = next(k for k, v in enumerate(vars_list) if v[0] == c and r.x[k] > 0.5)
        chosen[c] = (vars_list[sel][1], vars_list[sel][2])
        row = np.zeros(nv); row[sel] = 1.0
        rows_A.append(row); lb.append(1.0); ub.append(1.0)

    parts = [f"{crews[c]['id']}:{jobs[chosen[c][0]]['id']}>{jobs[chosen[c][1]]['id']}" for c in crew_order]
    return f"{'|'.join(parts)}|{opt_cost}"

def solve_line_of_sight(article):
    from fractions import Fraction
    data = article['attachments'][0]['json']
    rays = data['rays'] # [id, [px,py,pz], [dx,dy,dz]]
    target_sha = data.get('answer_sha256')
    n = len(rays)

    def hits_ray(X, p, d):
        # X = p + t*d for some t >= 0 (rational t >= 0, wait check if t > 0)
        t = None
        for k in range(3):
            diff = X[k] - p[k]
            if d[k] == 0:
                if diff != 0: return False
            else:
                tk = Fraction(diff, d[k])
                if tk < 0: return False
                if t is None: t = tk
                elif t != tk: return False
        return t is not None

    votes = Counter()
    for i in range(n):
        p1, d1 = rays[i][1], rays[i][2]
        for j in range(i + 1, n):
            p2, d2 = rays[j][1], rays[j][2]
            # Solve p1 + t1*d1 = p2 + t2*d2
            # Try pairs of coords (a, b) with nonzero det
            sol = None
            for a, b in ((0, 1), (0, 2), (1, 2)):
                det = d1[a] * (-d2[b]) - (-d2[a]) * d1[b]
                if det != 0:
                    rhs_a = p2[a] - p1[a]
                    rhs_b = p2[b] - p1[b]
                    t1 = Fraction(rhs_a * (-d2[b]) - (-d2[a]) * rhs_b, det)
                    t2 = Fraction(d1[a] * rhs_b - rhs_a * d1[b], det)
                    if t1 >= 0 and t2 >= 0:
                        c = 3 - a - b
                        if p1[c] + t1 * d1[c] == p2[c] + t2 * d2[c]:
                            X = tuple(p1[k] + t1 * d1[k] for k in range(3))
                            if all(coord.denominator == 1 for coord in X):
                                sol = tuple(coord.numerator for coord in X)
                    break
            if sol is not None:
                votes[sol] += 1

    # Check top candidates by exact ray support
    for X, _ in votes.most_common(10):
        non_true = sorted(rid for rid, p, d in rays if not hits_ray(X, p, d))
        ans = f"{X[0]},{X[1]},{X[2]}|{','.join(non_true)}"
        if not target_sha or hashlib.sha256(ans.encode()).hexdigest() == target_sha:
            return ans
    raise ValueError("Line of Sight failed")

def solve_numbered_shares(article):
    data = article['attachments'][0]['json']
    p = data['p']
    shares = data['shares']
    target_sha = data.get('answer_sha256')

    uv_to_x = {((x*x + 17*x + 9) % p, (x*x*x + 3*x) % p): x for x in range(1, 101)}
    obs = [(uv_to_x[(u, v)], y) for u, v, y in shares]

    word_to_num = {'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12}
    m_deg = re.search(r'degree[- ]([a-z]+|\d+)', article['prompt'].lower())
    deg = int(m_deg.group(1)) if m_deg.group(1).isdigit() else word_to_num[m_deg.group(1)]
    m_err = re.search(r'with\s+([a-z]+|\d+)\s+altered', article['prompt'].lower())
    e = int(m_err.group(1)) if m_err.group(1).isdigit() else word_to_num[m_err.group(1)]

    # Berlekamp-Welch: Q(x) - y*E(x) = 0, deg(Q) <= deg+e (deg+e+1 coeffs), E monic deg e (e coeffs)
    # sum_{i=0}^{deg+e} q_i x^i - y * sum_{j=0}^{e-1} e_j x^j = y * x^e
    n_q = deg + e + 1
    n_e = e
    ncols = n_q + n_e
    M = []
    for x, y in obs:
        row = [pow(x, i, p) for i in range(n_q)] + [(-y * pow(x, j, p)) % p for j in range(n_e)] + [(y * pow(x, e, p)) % p]
        M.append(row)

    m = len(M)
    row = 0
    pivs = []
    for col in range(ncols):
        piv = next((r for r in range(row, m) if M[r][col] % p != 0), None)
        if piv is None: continue
        M[row], M[piv] = M[piv], M[row]
        inv = pow(M[row][col], -1, p)
        M[row] = [(v * inv) % p for v in M[row]]
        for r in range(m):
            if r != row and M[r][col] != 0:
                fac = M[r][col]
                M[r] = [(M[r][c] - fac * M[row][c]) % p for c in range(ncols + 1)]
        pivs.append(col); row += 1
    sol = [0] * ncols
    for r, col in enumerate(pivs):
        sol[col] = M[r][ncols]

    Q = sol[:n_q]
    E = sol[n_q:] + [1]
    # Polynomial division Q / E (descending)
    Qd, Ed = Q[::-1], E[::-1]
    fd, rem = [], Qd[:]
    for i in range(len(Qd) - len(Ed) + 1):
        coef = rem[i] % p
        fd.append(coef)
        for j in range(len(Ed)):
            rem[i + j] = (rem[i + j] - coef * Ed[j]) % p
    assert all(r % p == 0 for r in rem), "Numbered Shares non-zero remainder"
    f = fd[::-1]
    ans = ','.join(map(str, f))
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_carry_cipher(article):
    data = article['attachments'][0]['json']
    p = data['p']
    probes = data['probes']
    target = data['target']
    target_sha = data.get('answer_sha256')

    # From i=0 across probes: y0 = a*x0 + (b + S0) mod p
    votes_ac = Counter()
    for i in range(len(probes)):
        x1, y1 = probes[i][0][0], probes[i][1][0]
        for j in range(i + 1, len(probes)):
            x2, y2 = probes[j][0][0], probes[j][1][0]
            if x1 == x2: continue
            a = ((y1 - y2) * pow((x1 - x2) % p, -1, p)) % p
            c = (y1 - a * x1) % p
            votes_ac[(a, c)] += 1
    (a, c), _ = votes_ac.most_common(1)[0]

    # From i=1: y1 = a*x1 + c + 2*S0 + 5*x0 + y0 mod p
    inv2 = pow(2, -1, p)
    s0_votes = Counter()
    for xs, ys in probes:
        s0 = ((ys[1] - a * xs[1] - c - 5 * xs[0] - ys[0]) * inv2) % p
        s0_votes[s0] += 1
    S0, _ = s0_votes.most_common(1)[0]
    b = (c - S0) % p

    # Invert target
    inv_a = pow(a, -1, p)
    S = S0
    msg = []
    for y in target:
        x = ((y - b - S) * inv_a) % p
        msg.append(x)
        S = (3 * S + 5 * x + y) % p
    ans = bytes(msg).decode('ascii')
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_signed_road_register(article):
    from scipy.optimize import linprog
    data = article['attachments'][0]['json']
    cons = data['constraints'] # [a, b, d]
    target_sha = data.get('answer_sha256')
    stations = sorted({c[0] for c in cons} | {c[1] for c in cons})
    sidx = {s: i for i, s in enumerate(stations)}
    ns = len(stations)
    nc = len(cons)

    # L1 regression: x[b] - x[a] = d, fix x[0] = 0
    X = np.zeros((nc, ns), dtype=float)
    Y = np.zeros(nc, dtype=float)
    for k, (a, b, d) in enumerate(cons):
        X[k, sidx[b]] = 1.0
        X[k, sidx[a]] = -1.0
        Y[k] = d

    c_lp = np.concatenate([np.zeros(ns), np.ones(nc)])
    A_ub = np.vstack([
        np.hstack([X, -np.eye(nc)]),
        np.hstack([-X, -np.eye(nc)]),
    ])
    b_ub = np.concatenate([Y, -Y])
    A_eq = np.zeros((1, ns + nc)); A_eq[0, 0] = 1.0
    b_eq = np.array([0.0])
    bounds = [(None, None)] * ns + [(0, None)] * nc
    res = linprog(c_lp, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds, method='highs')
    assert res.success
    xs = np.round(res.x[:ns]).astype(int)

    order_asc = [stations[i] for i in np.argsort(xs)]
    for cand_ord in (order_asc, order_asc[::-1]):
        ans = ','.join(cand_ord)
        if not target_sha or hashlib.sha256(ans.encode()).hexdigest() == target_sha:
            return ans
    raise ValueError("Signed Road Register SHA mismatch")

def solve_phase_mesh(article):
    data = article['attachments'][0]['json']
    p = data['modulus']
    anc_nm, anc_val = data['anchor']
    nodes = data['nodes']
    nidx = {nm: i for i, nm in enumerate(nodes)}
    n = len(nodes)
    readings = data['readings']
    faults = data['faults']

    # Directed delta matrix: delta[a][b] = phase[b] - phase[a] mod p
    delta = [[None] * n for _ in range(n)]
    for r in readings:
        u, v, d = nidx[r['a']], nidx[r['b']], r['delta']
        delta[u][v] = d % p
        delta[v][u] = (-d) % p

    anc = nidx[anc_nm]
    phase = [0] * n
    phase[anc] = anc_val

    # Initial 2-hop triangle voting from anchor
    for v in range(n):
        if v == anc: continue
        votes = Counter()
        if delta[anc][v] is not None:
            votes[(anc_val + delta[anc][v]) % p] += 1
        for w in range(n):
            if w != anc and w != v and delta[anc][w] is not None and delta[w][v] is not None:
                votes[(anc_val + delta[anc][w] + delta[w][v]) % p] += 1
        phase[v] = votes.most_common(1)[0][0]

    # Iterative 1-hop majority refinement
    for _ in range(5):
        changed = False
        for v in range(n):
            if v == anc: continue
            votes = Counter((phase[u] + delta[u][v]) % p for u in range(n) if u != v and delta[u][v] is not None)
            best_val = votes.most_common(1)[0][0]
            if best_val != phase[v]:
                phase[v] = best_val
                changed = True
        if not changed:
            break

    bad_ids = sorted(r['id'] for r in readings if (phase[nidx[r['b']]] - phase[nidx[r['a']]]) % p != r['delta'] % p)
    assert len(bad_ids) == faults, f"Phase Mesh bad count {len(bad_ids)} != {faults}"
    return f"{','.join(map(str, phase))}|{','.join(bad_ids)}"

def solve_mutual_preference(article):
    data = article['attachments'][0]['json']
    lpref = data['left_preferences']
    rpref = data['right_preferences']
    costs = data['costs']
    n = len(lpref)
    lrank = [{r: k for k, r in enumerate(lpref[l])} for l in range(n)]
    rrank = [{l: k for k, l in enumerate(rpref[r])} for r in range(n)]

    nvars = n * n
    def idx(l, r): return l * n + r
    rows_A, lb, ub = [], [], []
    # Matching eqs
    for l in range(n):
        row = np.zeros(nvars)
        for r in range(n): row[idx(l, r)] = 1.0
        rows_A.append(row); lb.append(1.0); ub.append(1.0)
    for r in range(n):
        row = np.zeros(nvars)
        for l in range(n): row[idx(l, r)] = 1.0
        rows_A.append(row); lb.append(1.0); ub.append(1.0)
    # Stability constraints: x[l, r] + sum_{r' <l r} x[l, r'] + sum_{l' <r l} x[l', r] >= 1
    for l in range(n):
        for r in range(n):
            row = np.zeros(nvars)
            row[idx(l, r)] = 1.0
            for rp in range(n):
                if lrank[l][rp] < lrank[l][r]:
                    row[idx(l, rp)] = 1.0
            for lp in range(n):
                if rrank[r][lp] < rrank[r][l]:
                    row[idx(lp, r)] = 1.0
            rows_A.append(row); lb.append(1.0); ub.append(np.inf)

    c_vec = np.array([costs[l][r] for l in range(n) for r in range(n)], dtype=float)
    res = milp(c=c_vec, integrality=np.ones(nvars), bounds=Bounds(0, 1), constraints=LinearConstraint(np.array(rows_A), lb, ub))
    assert res.success
    opt = int(round(res.fun))

    # Lex-smallest right-partner vector in left order
    rows_A.append(c_vec); lb.append(opt); ub.append(opt)
    chosen = []
    for l in range(n):
        obj = np.zeros(nvars)
        for r in range(n): obj[idx(l, r)] = r
        rr = milp(c=obj, integrality=np.ones(nvars), bounds=Bounds(0, 1), constraints=LinearConstraint(np.array(rows_A), lb, ub))
        assert rr.success
        rv = int(round(rr.fun))
        chosen.append(rv)
        row = np.zeros(nvars); row[idx(l, rv)] = 1.0
        rows_A.append(row); lb.append(1.0); ub.append(1.0)
    return f"{opt}|{','.join(map(str, chosen))}"

def solve_quiet_carrier(article):
    card, pilot_raw, cap_raw = None, None, None
    for att in article['attachments']:
        if att['name'].endswith('.json'): card = att['json']
        elif 'pilot' in att['name']: pilot_raw = base64.b64decode(att['base64'])
        elif 'capture' in att['name']: cap_raw = base64.b64decode(att['base64'])

    pilot = np.frombuffer(pilot_raw, dtype='<i2').astype(float)
    cap = np.frombuffer(cap_raw, dtype='<i2').astype(float)

    # 1. Measure chip run lengths from pilot (alternating signs)
    signs = np.sign(pilot)
    # Remove any leading/trailing zeros
    nz = np.where(signs != 0)[0]
    signs = signs[nz[0]:nz[-1]+1]
    changes = np.where(signs[1:] != signs[:-1])[0] + 1
    runs = np.diff(np.r_[0, changes, len(signs)])
    base = int(min(runs))
    extra_idxs = [i + 1 for i, r in enumerate(runs) if r == base + 1]
    # Infer p from extra_idxs
    p = None
    for cand_p in card['extra_period_candidates']:
        if all(idx % cand_p == 0 for idx in extra_idxs[:10]):
            p = cand_p; break
    assert p is not None, f"Could not infer extra period from runs {runs[:40]}"

    codes = [np.array(c, dtype=float) for c in card['chip_candidates']]
    clen = len(codes[0])
    sync_bits = [int(b) for b in card['sync']]
    sync_signs = np.array([1.0 if b == 1 else -1.0 for b in sync_bits])
    pbytes = card['payload_bytes']
    n_cw = pbytes * 2
    n_total_bits = len(sync_bits) + n_cw * 7
    n_total_chips = n_total_bits * clen

    # Precompute sample length of each chip c (0-based, 1-based is c+1)
    chip_lens = np.array([base + (1 if (c + 1) % p == 0 else 0) for c in range(n_total_chips)], dtype=int)
    chip_starts = np.r_[0, np.cumsum(chip_lens)]
    total_samples = int(chip_starts[-1])

    # Helper to expand a sequence of chips into samples
    def expand_chips(chips):
        return np.repeat(chips, chip_lens[:len(chips)])

    def hamming74_decode(cw):
        # cw is 7 bits (1-based positions 1..7)
        b = list(cw)
        s1 = b[0] ^ b[2] ^ b[4] ^ b[6]
        s2 = b[1] ^ b[2] ^ b[5] ^ b[6]
        s4 = b[3] ^ b[4] ^ b[5] ^ b[6]
        err = s1 + 2 * s2 + 4 * s4
        if err > 0:
            b[err - 1] ^= 1
        # Data bits MSB-first at positions 3, 5, 6, 7 (0-based: 2, 4, 5, 6)
        return (b[2] << 3) | (b[4] << 2) | (b[5] << 1) | b[6]

    s_lo, s_hi = card['start_interval']
    # Correlate sync template for each candidate code across [s_lo, s_hi]
    sync_chip_count = len(sync_bits) * clen
    sync_samp_len = int(chip_starts[sync_chip_count])

    peaks = []
    for ci, code in enumerate(codes):
        sync_chips = np.concatenate([sgn * code for sgn in sync_signs])
        tmpl = expand_chips(sync_chips)
        # Slide over [s_lo, s_hi]
        best_pos = None
        best_abs = -1.0
        for st in range(s_lo, min(s_hi + 1, len(cap) - total_samples + 1)):
            cval = float(np.dot(cap[st:st+sync_samp_len], tmpl))
            if abs(cval) > best_abs:
                best_abs = abs(cval)
                best_pos = (st, 1.0 if cval > 0 else -1.0)
        if best_pos is not None:
            peaks.append((best_abs, ci, best_pos[0], best_pos[1]))

    peaks.sort(reverse=True)
    for _, ci, st, pol in peaks:
        code = codes[ci]
        # Despread all n_total_bits
        # Compute per-chip average sample value starting at st
        # Fast vectorized sum over chip spans using cumsum!
        seg = cap[st:st+total_samples]
        cs = np.r_[0.0, np.cumsum(seg)]
        chip_sums = cs[chip_starts[1:]] - cs[chip_starts[:-1]]
        chip_mat = chip_sums.reshape(n_total_bits, clen)
        bit_corrs = chip_mat @ (pol * code)
        bits = [1 if v > 0 else 0 for v in bit_corrs]
        if bits[:len(sync_bits)] != sync_bits:
            continue
        pbits = bits[len(sync_bits):]
        # Deinterleave column-major: all 1st bits (n_cw), all 2nd bits (n_cw), ..., all 7th bits (n_cw)
        nibbles = []
        for i in range(n_cw):
            cw = [pbits[col * n_cw + i] for col in range(7)]
            nibbles.append(hamming74_decode(cw))
        for hi_first in (True, False):
            bs = bytearray()
            for i in range(0, n_cw, 2):
                if hi_first:
                    bs.append((nibbles[i] << 4) | nibbles[i + 1])
                else:
                    bs.append((nibbles[i + 1] << 4) | nibbles[i])
            msg_b = bytes(bs[:-4])
            crc_b = struct.unpack('>I', bytes(bs[-4:]))[0]
            if (zlib.crc32(msg_b) & 0xffffffff) == crc_b and all(32 <= b < 127 for b in msg_b):
                return msg_b.decode('ascii')
    raise ValueError("Quiet Carrier failed")

def solve_root_register(article):
    import sympy as sp
    data = article['attachments'][0]['json']
    p = data['p']
    coeffs = data['coefficients']
    target_sha = data.get('answer_sha256')
    x = sp.Symbol('x')
    for order_coeffs in (coeffs[::-1], coeffs):
        # Monic check: leading coeff == 1
        if order_coeffs[0] != 1:
            continue
        poly = sp.Poly(order_coeffs, x, modulus=p)
        roots = sorted(int(r) % p for r in poly.ground_roots().keys())
        if len(roots) == len(coeffs) - 1:
            ans = ','.join(map(str, roots))
            if not target_sha or hashlib.sha256(ans.encode()).hexdigest() == target_sha:
                return ans
    raise ValueError("Root Register failed")

def solve_circular_multiplication(article):
    import sympy as sp
    data = article['attachments'][0]['json']
    p = data['p']
    probes = data['probes']
    target = data['target']
    target_sha = data.get('answer_sha256')
    L = len(probes[0][0])

    # Recover kernel k[0..L-1] such that y[i] = sum_j k[j] * x[(i - j) % L] mod p
    # Use probe 0 (or stack probes)
    rows_M = []
    rhs = []
    for xs, ys in probes[:3]:
        for i in range(L):
            rows_M.append([xs[(i - j) % L] % p for j in range(L)])
            rhs.append(ys[i] % p)

    # Solve mod p using Gaussian elimination
    m, n = len(rows_M), L
    aug = [rows_M[i][:] + [rhs[i]] for i in range(m)]
    row = 0
    pivs = []
    for col in range(n):
        piv = next((r for r in range(row, m) if aug[r][col] % p != 0), None)
        if piv is None: continue
        aug[row], aug[piv] = aug[piv], aug[row]
        inv = pow(aug[row][col], -1, p)
        aug[row] = [(v * inv) % p for v in aug[row]]
        for r in range(m):
            if r != row and aug[r][col] != 0:
                fac = aug[r][col]
                aug[r] = [(aug[r][c] - fac * aug[row][c]) % p for c in range(n + 1)]
        pivs.append(col); row += 1
    k = [aug[r][n] for r in range(n)]

    # Build LxL circulant matrix C where C[i, j] = k[(i - j) % L]
    C = sp.Matrix([[k[(i - j) % L] for j in range(L)] for i in range(L)])
    C_inv = C.inv_mod(p)

    out_bytes = bytearray()
    for blk in target:
        v = sp.Matrix(blk)
        dec = (C_inv * v) % p
        out_bytes.extend(int(dec[i]) for i in range(L))
    ans = bytes(out_bytes).rstrip(b'\x00').decode('ascii')
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_two_half_rounds(article):
    data = article['attachments'][0]['json']
    probes = data['probes']
    target = data['target']
    target_sha = data.get('answer_sha256')

    for l_hi in (True, False):
        def split(b):
            return ((b >> 4) & 15, b & 15) if l_hi else (b & 15, (b >> 4) & 15)
        def join(L, R):
            return ((L << 4) | R) if l_hi else ((R << 4) | L)
        F, G = {}, {}
        ok = True
        for x, y in probes:
            L, R = split(x)
            L1, R1 = split(y)
            fval = L ^ L1
            gval = R ^ R1
            if R in F and F[R] != fval: ok = False; break
            if L1 in G and G[L1] != gval: ok = False; break
            F[R] = fval; G[L1] = gval
        if not ok: continue
        # Invert target
        msg = []
        for y in target:
            L1, R1 = split(y)
            if L1 not in G: ok = False; break
            R = R1 ^ G[L1]
            if R not in F: ok = False; break
            L = L1 ^ F[R]
            msg.append(join(L, R))
        if ok and all(32 <= b < 127 for b in msg):
            ans = bytes(msg).decode('ascii')
            if not target_sha or hashlib.sha256(ans.encode()).hexdigest() == target_sha:
                return ans
    raise ValueError("Two Half-Rounds failed")

def solve_polyform_foundry(article):
    data = article['attachments'][0]['json']
    W, H = data['width'], data['height']
    holes = set(tuple(p) for p in data['holes'])
    pieces = data['pieces']
    anchors = {k: tuple(v) for k, v in data['anchors'].items()}
    pids = sorted(pieces.keys())

    valid_cells = [(x, y) for y in range(H) for x in range(W) if (x, y) not in holes]
    cell_idx = {c: i for i, c in enumerate(valid_cells)}
    ncells = len(valid_cells)
    npieces = len(pids)

    def orientations(cells):
        res = set()
        for flip in (False, True):
            pts = [(-x if flip else x, y) for x, y in cells]
            for _ in range(4):
                pts = [(-y, x) for x, y in pts]
                mx = min(x for x, _ in pts)
                my = min(y for _, y in pts)
                norm = tuple(sorted((x - mx, y - my) for x, y in pts))
                res.add(norm)
        return list(res)

    # Generate valid placements for each piece (must cover its anchor if anchored)
    placements = [] # (piece_idx, tuple_of_global_cells)
    for pi, pid in enumerate(pids):
        anc = anchors.get(pid)
        seen_p = set()
        for shape in orientations(pieces[pid]):
            if anc is not None:
                ax, ay = anc
                for sx, sy in shape:
                    dx, dy = ax - sx, ay - sy
                    gcells = tuple(sorted((x + dx, y + dy) for x, y in shape))
                    if gcells in seen_p: continue
                    if all(c in cell_idx for c in gcells):
                        seen_p.add(gcells)
                        placements.append((pi, gcells))
            else:
                for dx in range(W):
                    for dy in range(H):
                        gcells = tuple(sorted((x + dx, y + dy) for x, y in shape))
                        if gcells in seen_p: continue
                        if all(c in cell_idx for c in gcells):
                            seen_p.add(gcells)
                            placements.append((pi, gcells))

    nv = len(placements)
    rows_A = np.zeros((npieces + ncells, nv))
    for k, (pi, gcells) in enumerate(placements):
        rows_A[pi, k] = 1.0
        for c in gcells:
            rows_A[npieces + cell_idx[c], k] = 1.0
    ones = np.ones(npieces + ncells)
    res = milp(c=np.zeros(nv), integrality=np.ones(nv), bounds=Bounds(0, 1), constraints=LinearConstraint(rows_A, ones, ones))
    assert res.success, f"Polyform Foundry MILP failed: {res.message}"

    by_pid = {}
    for k, (pi, gcells) in enumerate(placements):
        if res.x[k] > 0.5:
            # Sort by row (y) then column (x), format x.y
            sc = sorted(gcells, key=lambda c: (c[1], c[0]))
            by_pid[pids[pi]] = ','.join(f"{x}.{y}" for x, y in sc)
    return '|'.join(f"{pid}:{by_pid[pid]}" for pid in pids)

def solve_factory_interlock(article):
    import heapq
    data = article['attachments'][0]['json']
    nm = data['machines']
    jobs = data['jobs']
    nj = len(jobs)
    ops_per_job = [len(j) for j in jobs]
    total_ops = sum(ops_per_job)

    # Precompute remaining job work from progress p
    rem_job = [[sum(d for _, d in jobs[j][p:]) for p in range(ops_per_job[j] + 1)] for j in range(nj)]

    def lower_bound(prog, jr, mr):
        lb = max(mr)
        mrem = [0] * nm
        for j in range(nj):
            p = prog[j]
            if p < ops_per_job[j]:
                v = jr[j] + rem_job[j][p]
                if v > lb: lb = v
                for m, d in jobs[j][p:]:
                    mrem[m] += d
        for m in range(nm):
            if mr[m] + mrem[m] > lb:
                lb = mr[m] + mrem[m]
        return lb

    # Step 1: A* to find exact minimum makespan
    init_prog = (0,) * nj
    init_jr = (0,) * nj
    init_mr = (0,) * nm
    init_lb = lower_bound(init_prog, init_jr, init_mr)
    pq = [(init_lb, 0, init_prog, init_jr, init_mr)]
    seen = {}
    opt_ms = None
    while pq:
        lb, done, prog, jr, mr = heapq.heappop(pq)
        if done == total_ops:
            opt_ms = max(mr)
            break
        state = (prog, jr, mr)
        if state in seen: continue
        seen[state] = True
        for j in range(nj):
            p = prog[j]
            if p < ops_per_job[j]:
                m, d = jobs[j][p]
                fin = max(jr[j], mr[m]) + d
                nprog = prog[:j] + (p + 1,) + prog[j+1:]
                njr = jr[:j] + (fin,) + jr[j+1:]
                nmr = mr[:m] + (fin,) + mr[m+1:]
                if (nprog, njr, nmr) not in seen:
                    nlb = lower_bound(nprog, njr, nmr)
                    heapq.heappush(pq, (nlb, done + 1, nprog, njr, nmr))
    assert opt_ms is not None

    # Step 2: Lex-ordered DFS pruned by opt_ms + memo of dead states
    dead = set()
    seq = []
    def dfs(prog, jr, mr, done):
        if done == total_ops:
            return max(mr) == opt_ms
        state = (prog, jr, mr)
        if state in dead:
            return False
        for j in range(nj):
            p = prog[j]
            if p < ops_per_job[j]:
                m, d = jobs[j][p]
                fin = max(jr[j], mr[m]) + d
                if fin > opt_ms: continue
                nprog = prog[:j] + (p + 1,) + prog[j+1:]
                njr = jr[:j] + (fin,) + jr[j+1:]
                nmr = mr[:m] + (fin,) + mr[m+1:]
                if lower_bound(nprog, njr, nmr) <= opt_ms:
                    seq.append(j)
                    if dfs(nprog, njr, nmr, done + 1):
                        return True
                    seq.pop()
        dead.add(state)
        return False

    assert dfs(init_prog, init_jr, init_mr, 0)
    return f"{opt_ms}|{','.join(map(str, seq))}"

def solve_last_logbook(article):
    amb_d, obs_d, hdr_d = None, None, None
    for att in article['attachments']:
        if 'amber' in att['name']: amb_d = att['json']
        elif 'obsidian' in att['name']: obs_d = att['json']
        elif 'header' in att['name']: hdr_d = att['json']

    # Clock offsets: raw - trusted per medium
    by_med = defaultdict(list)
    for row in hdr_d['clock_calibration']:
        by_med[row['medium']].append(row['raw'] - row['trusted'])
    off_amb = Counter(by_med['amber']).most_common(1)[0][0]
    off_obs = Counter(by_med['obsidian']).most_common(1)[0][0]

    # Index fragments by corrected timestamp
    amb_by_t = defaultdict(list)
    for f in amb_d['fragments']:
        amb_by_t[f['raw_time'] - off_amb].append(f['fragment'])
    obs_by_t = defaultdict(list)
    for f in obs_d['fragments']:
        obs_by_t[f['raw_time'] - off_obs].append(f['fragment'])

    # Index headers by digest
    by_digest = defaultdict(list)
    for h in hdr_d['headers']:
        by_digest[h['digest']].append(h)

    def match_payload(h):
        t = h['time']
        c_amb = []
        c_obs = []
        for dt in range(-2, 3):
            c_amb.extend(amb_by_t[t + dt])
            c_obs.extend(obs_by_t[t + dt])
        prefix = f"{h['id']}|{h['sequence']}|{h['time']}|"
        suffix = f"|{h['parent']}"
        target = h['digest']
        for a in set(c_amb):
            for o in set(c_obs):
                pay = a + o
                if hashlib.sha256((prefix + pay + suffix).encode('utf-8')).hexdigest() == target:
                    return pay
        return None

    # Walk backwards from terminal to genesis of length `records`
    n_rec = hdr_d['records']
    genesis = hdr_d['genesis']
    terminal = hdr_d['terminal']

    def build_chain(dig, exp_seq):
        for h in by_digest[dig]:
            if h['sequence'] != exp_seq: continue
            pay = match_payload(h)
            if pay is None: continue
            if exp_seq == 0:
                if h['parent'] == genesis:
                    return [(h, pay)]
            else:
                prev_chain = build_chain(h['parent'], exp_seq - 1)
                if prev_chain is not None:
                    return prev_chain + [(h, pay)]
        return None

    chain = build_chain(terminal, n_rec - 1)
    assert chain is not None and len(chain) == n_rec
    ids = [h['id'] for h, _ in chain]
    all_pay = ''.join(pay for _, pay in chain)
    pay_sha = hashlib.sha256(all_pay.encode('utf-8')).hexdigest()
    return f"{','.join(ids)}|{pay_sha}"

def solve_rotated_bit_bus(article):
    data = article['attachments'][0]['json']
    probes = data['probes']
    target = data['target']
    target_sha = data.get('answer_sha256')

    perm = [None] * 32
    mask = [0] * 32
    for j in range(32):
        best = (-1, None, None)
        for src in range(32):
            same = sum(1 for x, y in probes if ((x >> src) & 1) == ((y >> j) & 1))
            if same > best[0]:
                best = (same, src, 0)
            diff = len(probes) - same
            if diff > best[0]:
                best = (diff, src, 1)
        perm[j] = best[1]
        mask[j] = best[2]

    out = bytearray()
    for y in target:
        x = 0
        for j in range(32):
            b = ((y >> j) & 1) ^ mask[j]
            x |= (b << perm[j])
        out.extend(x.to_bytes(4, 'little'))
    ans = bytes(out).rstrip(b'\x00').decode('ascii')
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_residue_chronicle(article):
    cap_d, cal_d = None, None
    for att in article['attachments']:
        if 'capture' in att['name']: cap_d = att['json']
        else: cal_d = att['json']

    bit_lim = cap_d['bit_limit']
    limit = 1 << bit_lim
    faults = cap_d['faults']
    target_sha = cap_d['sha256']
    nbytes = (bit_lim + 7) // 8

    cap_map = {r['channel']: r['captured'] for r in cap_d['records']}
    ch_data = [] # (ch_id, p, residue)
    for ch in cal_d['channels']:
        cid = ch['channel']
        p = ch['modulus']
        tvs = ch['test_vectors']
        votes = Counter()
        for i in range(len(tvs)):
            x1, y1 = tvs[i]
            for j in range(i + 1, len(tvs)):
                x2, y2 = tvs[j]
                if (x1 - x2) % p == 0: continue
                g = ((y1 - y2) * pow((x1 - x2) % p, -1, p)) % p
                b = (y1 - g * x1) % p
                votes[(g, b)] += 1
        (g, b), _ = votes.most_common(1)[0]
        r = ((cap_map[cid] - b) * pow(g, -1, p)) % p
        ch_data.append((cid, p, r))

    n = len(ch_data)
    expected_good = n - faults
    # Choose smallest subset size k whose minimum product > limit
    ps_sorted = sorted(p for _, p, _ in ch_data)
    k = 1
    prod = 1
    while prod < limit:
        prod *= ps_sorted[k - 1]
        k += 1
    k -= 1
    # Check if product of k smallest primes > limit; if not, k+1
    prod_k = 1
    for p in ps_sorted[:k]: prod_k *= p
    if prod_k < limit:
        k += 1

    # Fast CRT helper
    def fast_crt(idxs):
        x, M = 0, 1
        for i in idxs:
            _, p, r = ch_data[i]
            t = ((r - x) * pow(M % p, -1, p)) % p
            x += M * t
            M *= p
        return x, M

    rng = random.Random(2027)
    for _ in range(50000):
        idxs = rng.sample(range(n), k)
        x, M = fast_crt(idxs)
        if x < limit:
            bad = [cid for cid, p, r in ch_data if x % p != r]
            if len(bad) == faults:
                if hashlib.sha256(x.to_bytes(nbytes, 'big')).hexdigest() == target_sha:
                    return f"{x}|{','.join(sorted(bad))}"
    raise ValueError("Residue Chronicle RANSAC failed")

def solve_fractional_press(article):
    data = article['attachments'][0]['json']
    alpha = data['alphabet']
    weights = data['weights']
    length = data['length']
    num = int(data['tag_hex'], 16)
    den = 1 << data['denominator_power']
    target_crc = data['crc32']

    W = sum(weights)
    cum = [0]
    for w in weights:
        cum.append(cum[-1] + w)

    out = []
    for _ in range(length):
        # Find s such that cum[s]/W <= num/den < cum[s+1]/W
        # i.e. cum[s] * den <= num * W < cum[s+1] * den
        scaled = num * W
        # Binary search for s
        lo, hi = 0, len(alpha) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            if scaled < cum[mid] * den:
                hi = mid - 1
            elif scaled >= cum[mid + 1] * den:
                lo = mid + 1
            else:
                s = mid
                break
        out.append(alpha[s])
        num = scaled - cum[s] * den
        den = den * weights[s]
        g = math.gcd(num, den)
        num //= g
        den //= g

    msg = ''.join(out)
    assert (zlib.crc32(msg.encode('ascii')) & 0xffffffff) == target_crc
    return msg

def solve_walking_survey(article):
    import itertools
    data = article['attachments'][0]['json']
    grid = data['base']
    H = len(grid)
    W = len(grid[0])
    moves = data['moves']
    obs = data['observations']
    target_sha = data.get('answer_sha256')

    dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)]
    for perm in itertools.permutations(dirs):
        # Compute relative path offsets from (0, 0)
        rel = [(0, 0)]
        cx, cy = 0, 0
        for mv in moves:
            dx, dy = perm[mv]
            cx += dx; cy += dy
            rel.append((cx, cy))
        min_x = min(x for x, _ in rel); max_x = max(x for x, _ in rel)
        min_y = min(y for _, y in rel); max_y = max(y for _, y in rel)
        for x0 in range(-min_x, W - max_x):
            for y0 in range(-min_y, H - max_y):
                mism = 0
                for (rx, ry), ob in zip(rel, obs):
                    if grid[y0 + ry][x0 + rx] != ob:
                        mism += 1
                        if mism > 7: break
                if mism == 7:
                    xe, ye = x0 + rel[-1][0], y0 + rel[-1][1]
                    for cand in (f"{x0},{y0}|{xe},{ye}", f"{y0},{x0}|{ye},{xe}"):
                        if not target_sha or hashlib.sha256(cand.encode()).hexdigest() == target_sha:
                            return cand
    raise ValueError("Walking Survey failed")

def solve_unwritten_parities(article):
    data = article['attachments'][0]['json']
    W = data['width']
    N = W * W
    known = {int(k): int(v) for k, v in data['known'].items()}
    parities = data['parities']
    target_crc = data['checksum']

    unknowns = sorted(i for i in range(N) if i not in known)
    uidx = {cell: i for i, cell in enumerate(unknowns)}
    nu = len(unknowns)

    basis = {}
    for eq in parities:
        rhs = eq['parity']
        row = 0
        for cell in eq['cells']:
            if cell in known:
                rhs ^= known[cell]
            else:
                row |= (1 << uidx[cell])
        if rhs:
            row |= (1 << nu)
        while True:
            low = row & ((1 << nu) - 1)
            if low == 0:
                assert (row >> nu) == 0
                break
            piv = low.bit_length() - 1
            if piv in basis:
                row ^= basis[piv]
            else:
                basis[piv] = row
                break

    free_vars = [c for c in range(nu) if c not in basis]
    for mask in range(1 << len(free_vars)):
        sol = [0] * nu
        for fi, c in enumerate(free_vars):
            sol[c] = (mask >> fi) & 1
        for piv in sorted(basis.keys()):
            row = basis[piv]
            val = (row >> nu) & 1
            rem = row & ((1 << piv) - 1)
            while rem:
                lsb = rem & -rem
                c = lsb.bit_length() - 1
                val ^= sol[c]
                rem ^= lsb
            sol[piv] = val
        grid = [known[i] if i in known else sol[uidx[i]] for i in range(N)]
        s = ''.join(map(str, grid))
        if (zlib.crc32(s.encode('ascii')) & 0xffffffff) == target_crc:
            return s
    raise ValueError("Unwritten Parities failed")

def solve_mosaic_of_salt(article):
    from PIL import Image
    card = None
    tiles = {}
    for att in article['attachments']:
        if att['name'].endswith('.json'):
            card = att['json']
        elif att['name'].startswith('tiles/'):
            tid = att['name'].split('/')[-1].rsplit('.', 1)[0]
            img = Image.open(io.BytesIO(base64.b64decode(att['base64'])))
            tiles[tid] = np.array(img, dtype=np.int32)

    S = card['size']
    anchor = card['anchor']
    thr = card['threshold']
    tids = sorted(tiles.keys())
    nt = len(tids)
    t_idx = {tid: i for i, tid in enumerate(tids)}

    # For each tile t and clockwise quarter-turn k in 0..3:
    # np.rot90(arr, -k) rotates k*90 deg clockwise!
    # Store (top, right, bottom, left) edge arrays (each 22x3, oriented left->right / top->bottom) and dark flags (T, R, B, L)
    # Note: clockwise around tile: top=L->R, right=T->B, bottom=R->L, left=B->T
    # When tile A is left of B: A's right (T->B) vs B's left reversed (T->B) -> direct match on [1:23, 23] vs [1:23, 0]
    # When tile A is above B: A's bottom (L->R) vs B's top (L->R) -> direct match on [23, 1:23] vs [0, 1:23]
    edges_T, edges_R, edges_B, edges_L = [], [], [], []
    dark_mask = [] # 4-bit mask: bit0=T, bit1=R, bit2=B, bit3=L
    for i, tid in enumerate(tids):
        arr0 = tiles[tid]
        H, W, _ = arr0.shape
        eT, eR, eB, eL, dm = [], [], [], [], []
        for k in range(4):
            a = np.rot90(arr0, -k)
            top = a[0, 1:W-1]
            right = a[1:H-1, W-1]
            bot = a[H-1, 1:W-1]
            left = a[1:H-1, 0]
            eT.append(top); eR.append(right); eB.append(bot); eL.append(left)
            m = 0
            if top.max() <= 6: m |= 1
            if right.max() <= 6: m |= 2
            if bot.max() <= 6: m |= 4
            if left.max() <= 6: m |= 8
            dm.append(m)
        edges_T.append(eT); edges_R.append(eR); edges_B.append(eB); edges_L.append(eL)
        dark_mask.append(dm)

    # Required dark_mask for each grid cell (r, c)
    req_dm = [[0] * S for _ in range(S)]
    for r in range(S):
        for c in range(S):
            m = 0
            if r == 0: m |= 1
            if c == S - 1: m |= 2
            if r == S - 1: m |= 4
            if c == 0: m |= 8
            req_dm[r][c] = m

    # Group valid (tile_idx, k) states by their exact dark_mask
    states_by_dm = defaultdict(list)
    for i in range(nt):
        for k in range(4):
            states_by_dm[dark_mask[i][k]].append((i, k))

    # Precompute horizontal and vertical compatibility sets
    # For each state (i, k), list of compatible right neighbors (j, kj) and bottom neighbors (j, kj)
    # Using vectorized numpy L1 distance!
    all_states = [(i, k) for i in range(nt) for k in range(4)]
    st_id = {st: idx for idx, st in enumerate(all_states)}
    ns = len(all_states)
    R_mat = np.array([edges_R[i][k].reshape(-1) for i, k in all_states], dtype=np.int32)
    L_mat = np.array([edges_L[i][k].reshape(-1) for i, k in all_states], dtype=np.int32)
    B_mat = np.array([edges_B[i][k].reshape(-1) for i, k in all_states], dtype=np.int32)
    T_mat = np.array([edges_T[i][k].reshape(-1) for i, k in all_states], dtype=np.int32)

    # Compute pairwise L1 matrices (196 x 196)
    compat_H = np.zeros((ns, ns), dtype=bool)
    compat_V = np.zeros((ns, ns), dtype=bool)
    for u in range(ns):
        compat_H[u] = np.abs(L_mat - R_mat[u]).sum(axis=1) <= thr
        compat_V[u] = np.abs(T_mat - B_mat[u]).sum(axis=1) <= thr

    # Precompute for each state u and target dark_mask m, list of compatible right/bottom state IDs with dark_mask == m
    right_by_dm = [[[] for _ in range(16)] for _ in range(ns)]
    down_by_dm = [[[] for _ in range(16)] for _ in range(ns)]
    for u in range(ns):
        iu = all_states[u][0]
        for v in range(ns):
            iv, kv = all_states[v]
            if iv == iu: continue
            m = dark_mask[iv][kv]
            if compat_H[u, v]:
                right_by_dm[u][m].append(v)
            if compat_V[u, v]:
                down_by_dm[u][m].append(v)

    # Fix (0, 0) = anchor with req_dm[0][0] == 9 (Top + Left dark)
    anc_i = t_idx[anchor]
    anc_states = [st_id[(anc_i, k)] for k in range(4) if dark_mask[anc_i][k] == req_dm[0][0]]
    assert len(anc_states) == 1, f"Anchor states: {anc_states}"

    # Row-major backtracking!
    grid = [[-1] * S for _ in range(S)]
    used = [False] * nt
    grid[0][0] = anc_states[0]
    used[anc_i] = True

    def bt(pos):
        if pos == S * S:
            return True
        r, c = divmod(pos, S)
        m = req_dm[r][c]
        if r == 0:
            cands = right_by_dm[grid[r][c - 1]][m]
        elif c == 0:
            cands = down_by_dm[grid[r - 1][c]][m]
        else:
            # Intersection of right of (r, c-1) and down of (r-1, c)
            u_l = grid[r][c - 1]
            u_t = grid[r - 1][c]
            lst_l = right_by_dm[u_l][m]
            cands = [v for v in lst_l if compat_V[u_t, v]]
        for v in cands:
            ti = all_states[v][0]
            if used[ti]: continue
            used[ti] = True
            grid[r][c] = v
            if bt(pos + 1):
                return True
            used[ti] = False
            grid[r][c] = -1
        return False

    assert bt(1), "Mosaic of Salt backtracking failed"
    out = []
    for r in range(S):
        for c in range(S):
            ti, k = all_states[grid[r][c]]
            out.append(f"{tids[ti]}:{k}")
    return ','.join(out)

def solve_balanced_severance(article):
    data = article['attachments'][0]['json']
    n = data['vertices']
    k_left = data['left_size']
    edges = data['edges'] # [u, v, w]
    quotas = data['quotas']
    ne = len(edges)
    nvars = n + ne

    c_vec = np.array([0.0]*n + [float(w) for _, _, w in edges])
    rows_A, lb, ub = [], [], []
    # x[0] == 1
    r0 = np.zeros(nvars); r0[0] = 1.0
    rows_A.append(r0); lb.append(1.0); ub.append(1.0)
    # sum(x) == k_left
    r1 = np.zeros(nvars); r1[:n] = 1.0
    rows_A.append(r1); lb.append(float(k_left)); ub.append(float(k_left))
    # Quotas
    for q in quotas:
        rq = np.zeros(nvars)
        for v in q['vertices']: rq[v] = 1.0
        rows_A.append(rq); lb.append(float(q['left_count'])); ub.append(float(q['left_count']))
    # Cut linearization: y[e] - x[u] + x[v] >= 0 and y[e] + x[u] - x[v] >= 0
    for ei, (u, v, w) in enumerate(edges):
        ra = np.zeros(nvars); ra[n + ei] = 1.0; ra[u] = -1.0; ra[v] = 1.0
        rows_A.append(ra); lb.append(0.0); ub.append(np.inf)
        rb = np.zeros(nvars); rb[n + ei] = 1.0; rb[u] = 1.0; rb[v] = -1.0
        rows_A.append(rb); lb.append(0.0); ub.append(np.inf)

    integrality = np.array([1]*n + [0]*ne)
    res = milp(c=c_vec, integrality=integrality, bounds=Bounds(0, 1), constraints=LinearConstraint(np.array(rows_A), lb, ub))
    assert res.success
    opt = int(round(res.fun))

    # Fix cost == opt, then lex-smallest ascending left vertex vector (maximize x[1], x[2], ..., x[n-1])
    rows_A.append(c_vec); lb.append(float(opt)); ub.append(float(opt))
    left_vs = [0]
    for v in range(1, n):
        obj = np.zeros(nvars); obj[v] = -1.0
        r = milp(c=obj, integrality=integrality, bounds=Bounds(0, 1), constraints=LinearConstraint(np.array(rows_A), lb, ub))
        assert r.success
        xv = int(round(-r.fun))
        if xv == 1:
            left_vs.append(v)
        rv = np.zeros(nvars); rv[v] = 1.0
        rows_A.append(rv); lb.append(float(xv)); ub.append(float(xv))
    return f"{opt}|{','.join(map(str, left_vs))}"

def solve_meridian_ash(article):
    cp_d, sv_d = None, None
    for att in article['attachments']:
        if 'control' in att['name']: cp_d = att['json']
        else: sv_d = att['json']

    scales = cp_d['scales']
    valid_pf = cp_d['valid_per_frame']
    by_frame = defaultdict(list)
    for t in cp_d['ties']:
        by_frame[t['frame']].append(t)

    maps = {}
    bad_cp_ids = []
    for fid, ties in by_frame.items():
        found = None
        for swap in (False, True):
            for sx in (-1, 1):
                for sy in (-1, 1):
                    for sc in scales:
                        votes = Counter()
                        for t in ties:
                            lx, ly = t['local']
                            gx, gy = t['global']
                            nx, ny = (ly, lx) if swap else (lx, ly)
                            mx, my = sx * sc * nx, sy * sc * ny
                            votes[(gx - mx, gy - my)] += 1
                        (tx, ty), cnt = votes.most_common(1)[0]
                        if cnt == valid_pf:
                            found = (swap, sx, sy, sc, tx, ty)
                            break
                    if found: break
                if found: break
            if found: break
        assert found is not None, f"Meridian Ash frame {fid} failed"
        maps[fid] = found
        swap, sx, sy, sc, tx, ty = found
        for t in ties:
            lx, ly = t['local']
            nx, ny = (ly, lx) if swap else (lx, ly)
            if (sx * sc * nx + tx, sy * sc * ny + ty) != tuple(t['global']):
                bad_cp_ids.append(t['id'])

    # Map range stations to global coords
    granges = []
    for st in sv_d['stations']:
        swap, sx, sy, sc, tx, ty = maps[st['frame']]
        lx, ly = st['local']
        nx, ny = (ly, lx) if swap else (lx, ly)
        gx, gy = sx * sc * nx + tx, sy * sc * ny + ty
        granges.append((st['id'], gx, gy, st['square_range']))

    valid_r = sv_d['valid_ranges']
    lim = sv_d['limit']
    rng = random.Random(555)
    nr = len(granges)
    best = (0, None)
    for _ in range(5000):
        i0, i1, i2 = rng.sample(range(nr), 3)
        _, x0, y0, r0 = granges[i0]
        _, x1, y1, r1 = granges[i1]
        _, x2, y2, r2 = granges[i2]
        A = np.array([[2*(x1 - x0), 2*(y1 - y0)], [2*(x2 - x0), 2*(y2 - y0)]], dtype=float)
        if abs(np.linalg.det(A)) < 1e-6: continue
        rhs = np.array([
            x1*x1 + y1*y1 - r1 - (x0*x0 + y0*y0 - r0),
            x2*x2 + y2*y2 - r2 - (x0*x0 + y0*y0 - r0),
        ], dtype=float)
        sol = np.linalg.solve(A, rhs)
        bx, by = int(round(sol[0])), int(round(sol[1]))
        if abs(sol[0] - bx) > 1e-3 or abs(sol[1] - by) > 1e-3: continue
        if not (-lim <= bx <= lim and -lim <= by <= lim): continue
        cnt = sum(1 for _, gx, gy, rr in granges if (bx - gx)**2 + (by - gy)**2 == rr)
        if cnt > best[0]:
            best = (cnt, (bx, by))
            if cnt == valid_r:
                break
    assert best[0] == valid_r, f"Meridian Ash beacon failed: best={best}"
    bx, by = best[1]
    bad_r_ids = sorted(rid for rid, gx, gy, rr in granges if (bx - gx)**2 + (by - gy)**2 != rr)
    return f"{bx},{by}|{','.join(sorted(bad_cp_ids))}|{','.join(bad_r_ids)}"

def solve_state_bus(article):
    data = article['attachments'][0]['json']
    probes = data['probes'] # [s, inp, out, ns]
    target = data['target']
    target_sha = data.get('answer_sha256')
    tbl = {}
    for s, inp, out, ns in probes:
        tbl[(s, out)] = (inp, ns)
    cur = 0
    inps = []
    for y in target:
        inp, cur = tbl[(cur, y)]
        inps.append(str(inp))
    ans = ''.join(inps)
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_matching_vault(article):
    left_d, right_d = None, None
    for att in article['attachments']:
        if 'left' in att['name']: left_d = att['json']
        else: right_d = att['json']
    lrecs = left_d['records']
    rrecs = right_d['records']
    cals = right_d['calibration']
    cal_f = right_d['calibration_faults']
    rec_f = right_d['record_faults_per_signature']
    dim = len(lrecs[0]['signature'])
    min_good = len(cals) - cal_f

    # Recover (src, sgn, off) for each right channel j
    ch_map = []
    for j in range(dim):
        best = (-1, None, None, None)
        for src in range(dim):
            for sgn in (-1, 1):
                offs = [r[j] - sgn * l[src] for l, r in cals]
                off, cnt = Counter(offs).most_common(1)[0]
                if cnt > best[0]:
                    best = (cnt, src, sgn, off)
        assert best[0] >= min_good, f"Matching Vault ch {j} best={best}"
        ch_map.append((best[1], best[2], best[3]))

    # Transform each left signature and match against right records
    need_agree = dim - rec_f
    pairs = []
    for lr in sorted(lrecs, key=lambda r: r['id']):
        ls = lr['signature']
        mapped = [sgn * ls[src] + off for src, sgn, off in ch_map]
        matches = [rr['id'] for rr in rrecs if sum(a == b for a, b in zip(mapped, rr['signature'])) >= need_agree]
        assert len(matches) == 1, f"Left {lr['id']} matches: {matches}"
        pairs.append(f"{lr['id']}:{matches[0]}")
    return ','.join(pairs)

def solve_composite_register(article):
    import sympy as sp
    data = article['attachments'][0]['json']
    p = data['p']
    probes = data['probes']
    target = data['target']
    target_sha = data.get('answer_sha256')
    d = len(probes[0][0])
    n = len(probes)

    def solve_mod(M, rhs):
        # M is (d+1)x(d+1) mod p
        m = len(M)
        aug = [M[r][:] + [rhs[r] % p] for r in range(m)]
        for col in range(m):
            piv = next((r for r in range(col, m) if aug[r][col] % p != 0), None)
            if piv is None: return None
            aug[col], aug[piv] = aug[piv], aug[col]
            inv = pow(aug[col][col], -1, p)
            aug[col] = [(v * inv) % p for v in aug[col]]
            for r in range(m):
                if r != col and aug[r][col] != 0:
                    fac = aug[r][col]
                    aug[r] = [(aug[r][c] - fac * aug[col][c]) % p for c in range(m + 1)]
        return [aug[r][m] for r in range(m)]

    rng = random.Random(3737)
    A_rows = []
    b_vec = []
    for coord in range(d):
        best = (0, None)
        for _ in range(300):
            idxs = rng.sample(range(n), d + 1)
            M = [probes[k][0] + [1] for k in idxs]
            rhs = [probes[k][1][coord] for k in idxs]
            sol = solve_mod(M, rhs)
            if sol is None: continue
            cnt = sum(1 for x, y in probes if (sum(sol[j]*x[j] for j in range(d)) + sol[d]) % p == y[coord])
            if cnt > best[0]:
                best = (cnt, sol)
                if cnt >= n - 5: break
        assert best[0] >= n - 5, f"Composite Register coord {coord} best={best[0]}"
        A_rows.append(best[1][:d])
        b_vec.append(best[1][d])

    A_inv = sp.Matrix(A_rows).inv_mod(p)
    b_m = sp.Matrix(b_vec)
    out = bytearray()
    for y in target:
        dec = (A_inv * (sp.Matrix(y) - b_m)) % p
        out.extend(int(dec[i]) for i in range(d))
    ans = bytes(out).rstrip(b'\x00').decode('ascii')
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_network_projection(article):
    from scipy.optimize import linprog
    data = article['attachments'][0]['json']
    nodes = data['nodes']
    n = len(nodes)
    lcal = data['label_calibration']
    ptests = data['probe_tests']
    max_corr = data['max_corrupt_per_channel']

    # Step 1: Infer export permutation: perm[slot] = canonical_idx
    perm = [None] * n
    for slot in range(n):
        best = (-1, None)
        for src in range(n):
            cnt = sum(1 for can, exp in lcal if can[src] == exp[slot])
            if cnt > best[0]:
                best = (cnt, src)
        assert best[0] >= len(lcal) - 2
        perm[slot] = best[1]
    assert len(set(perm)) == n

    # Inverse map: canon_idx -> exported slot
    inv_perm = [0] * n
    for slot, src in enumerate(perm):
        inv_perm[src] = slot

    # Step 2: Recover each row u of adjacency matrix via L1 LP regression
    m = len(ptests)
    X = np.array([pt['probe'] for pt in ptests], dtype=float) # (m, n)
    adj = np.zeros((n, n), dtype=int)
    for u in range(n):
        slot = inv_perm[u]
        Y = np.array([pt['measured'][slot] for pt in ptests], dtype=float)
        # Drop column u (no self-loops)
        cols = [v for v in range(n) if v != u]
        Xu = X[:, cols]
        nc = n - 1
        c_lp = np.concatenate([np.zeros(nc), np.ones(m)])
        A_ub = np.vstack([
            np.hstack([Xu, -np.eye(m)]),
            np.hstack([-Xu, -np.eye(m)]),
        ])
        b_ub = np.concatenate([Y, -Y])
        bounds = [(0, 1)] * nc + [(0, None)] * m
        res = linprog(c_lp, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method='highs')
        assert res.success
        w = np.round(res.x[:nc]).astype(int)
        preds = np.round(Xu @ w).astype(int)
        bad = int(np.sum(preds != Y.astype(int)))
        assert bad <= max_corr, f"Network Projection node {u} bad={bad}"
        for idx_c, v in enumerate(cols):
            adj[u, v] = w[idx_c]

    assert np.array_equal(adj, adj.T), "Adjacency matrix not symmetric!"
    edges = []
    for u in range(n):
        for v in range(u + 1, n):
            if adj[u, v] == 1:
                a, b = sorted([nodes[u], nodes[v]])
                edges.append(f"{a}>{b}")
    edges.sort()
    return f"{','.join(edges)}|{','.join(map(str, perm))}"

def solve_prism_matrix(article):
    import sympy as sp
    cal_d, cap_d = None, None
    for att in article['attachments']:
        if 'calibrat' in att['name']: cal_d = att['json']
        else: cap_d = att['json']
    p = cal_d['modulus']
    lcal = cal_d['channel_labels']
    d = len(lcal[0]['canonical'])
    # Step 1: export permutation perm[slot] = canonical_idx
    perm = [None] * d
    for slot in range(d):
        best = max(range(d), key=lambda src: sum(1 for row in lcal if row['canonical'][src] == row['exported'][slot]))
        perm[slot] = best
    assert len(set(perm)) == d

    def unperm(exp_vec):
        res = [0] * d
        for slot, src in enumerate(perm):
            res[src] = exp_vec[slot]
        return res

    samples = [(s['id'], s['stimulus'], unperm(s['exported'])) for s in cal_d['samples']]
    n = len(samples)
    sfaults = cal_d['sample_faults']
    expected_good = n - sfaults

    def solve_mod_mat(M, Y_mat):
        # Solve M * W = Y_mat mod p where M is (d+1)x(d+1) and Y_mat is (d+1)xd
        m = d + 1
        aug = [M[r][:] + Y_mat[r][:] for r in range(m)]
        for col in range(m):
            piv = next((r for r in range(col, m) if aug[r][col] % p != 0), None)
            if piv is None: return None
            aug[col], aug[piv] = aug[piv], aug[col]
            inv = pow(aug[col][col], -1, p)
            aug[col] = [(v * inv) % p for v in aug[col]]
            for r in range(m):
                if r != col and aug[r][col] != 0:
                    fac = aug[r][col]
                    aug[r] = [(aug[r][c] - fac * aug[col][c]) % p for c in range(m + d)]
        # W is (d+1) x d; A_rows[coord] = [W[0..d-1][coord]], b[coord] = W[d][coord]
        A_rows = [[aug[j][m + coord] for j in range(d)] for coord in range(d)]
        b_vec = [aug[d][m + coord] for coord in range(d)]
        return A_rows, b_vec

    rng = random.Random(3838)
    best_model = None
    for _ in range(1000):
        idxs = rng.sample(range(n), d + 1)
        M = [samples[k][1] + [1] for k in idxs]
        Ym = [samples[k][2] for k in idxs]
        res = solve_mod_mat(M, Ym)
        if res is None: continue
        A_rows, b_vec = res
        good = 0
        for _, x, y in samples:
            pred = [(sum(A_rows[r][c] * x[c] for c in range(d)) + b_vec[r]) % p for r in range(d)]
            if pred == y: good += 1
        if good == expected_good:
            best_model = (A_rows, b_vec)
            break
    assert best_model is not None, "Prism Matrix RANSAC failed"
    A_rows, b_vec = best_model
    bad_ids = sorted(sid for sid, x, y in samples if [(sum(A_rows[r][c] * x[c] for c in range(d)) + b_vec[r]) % p for r in range(d)] != y)
    assert len(bad_ids) == sfaults

    A_inv = sp.Matrix(A_rows).inv_mod(p)
    b_m = sp.Matrix(b_vec)
    alpha = cap_d['alphabet']
    fb = cap_d['initial_feedback']
    chars = []
    for blk in cap_d['blocks']:
        y = unperm(blk)
        pre = (A_inv * (sp.Matrix(y) - b_m)) % p
        pt = [(int(pre[i]) - fb[i]) % p for i in range(d)]
        chars.extend(alpha[v] for v in pt)
        fb = y
    msg = ''.join(chars)
    assert (zlib.crc32(msg.encode('ascii')) & 0xffffffff) == cap_d['crc32']
    return f"{msg}|{','.join(bad_ids)}"

def solve_feedback_cell(article):
    data = article['attachments'][0]['json']
    p = data['p']
    probes = data['probes'] # [S, inp, S_next]
    inputs = data['inputs']
    term = data['terminal']
    target_sha = data.get('answer_sha256')

    votes = Counter()
    for i in range(len(probes)):
        s1, u1, n1 = probes[i]
        for j in range(i + 1, len(probes)):
            s2, u2, n2 = probes[j]
            det = (s1 * u2 - s2 * u1) % p
            if det == 0: continue
            inv_d = pow(det, -1, p)
            a = ((n1 * u2 - n2 * u1) * inv_d) % p
            b = ((s1 * n2 - s2 * n1) * inv_d) % p
            votes[(a, b)] += 1
    (a, b), _ = votes.most_common(1)[0]

    inv_a = pow(a, -1, p)
    cur = term
    for u in reversed(inputs):
        cur = ((cur - b * u) * inv_a) % p
    ans = str(cur)
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_sealed_cargo(article):
    data = article['attachments'][0]['json']
    weights = data['weights']
    cap = data['capacity']
    incompat = data['incompatibilities']
    n = len(weights)

    bad_mask = [0] * n
    for u, v in incompat:
        bad_mask[u] |= (1 << v)
        bad_mask[v] |= (1 << u)

    # Generate all valid non-empty bin masks grouped by their lowest item index
    bins_by_first = [[] for _ in range(n)]
    def gen_bins(first, cur_mask, cur_w, start_i, cur_tuple):
        bins_by_first[first].append((cur_tuple, cur_mask))
        for j in range(start_i, n):
            if cur_w + weights[j] <= cap and (cur_mask & bad_mask[j]) == 0:
                gen_bins(first, cur_mask | (1 << j), cur_w + weights[j], j + 1, cur_tuple + (j,))

    for i in range(n):
        if weights[i] <= cap:
            gen_bins(i, 1 << i, weights[i], i + 1, (i,))
        # Sort bins starting with i lexicographically by their item tuple!
        bins_by_first[i].sort(key=lambda x: x[0])

    # Memoized min bins for remaining mask
    memo = {0: 0}
    def min_bins(rem):
        if rem in memo:
            return memo[rem]
        first = (rem & -rem).bit_length() - 1
        best = n + 1
        for _, bm in bins_by_first[first]:
            if (bm & rem) == bm:
                v = 1 + min_bins(rem ^ bm)
                if v < best:
                    best = v
        memo[rem] = best
        return best

    full = (1 << n) - 1
    opt = min_bins(full)

    # Reconstruct lexicographically smallest container list
    containers = []
    rem = full
    while rem:
        first = (rem & -rem).bit_length() - 1
        cur_need = memo[rem]
        for tup, bm in bins_by_first[first]:
            if (bm & rem) == bm and 1 + memo[rem ^ bm] == cur_need:
                containers.append(tup)
                rem ^= bm
                break
    c_str = ';'.join(','.join(map(str, tup)) for tup in containers)
    return f"{opt}|{c_str}"

def solve_ghost_instrument(article):
    from scipy.optimize import linprog
    cal_d, a_d, b_d = None, None, None
    for att in article['attachments']:
        if 'calibrat' in att['name']: cal_d = att['json']
        elif 'instrument-a' in att['name']: a_d = att['json']
        elif 'instrument-b' in att['name']: b_d = att['json']

    # Step 1: Feature permutation perm[b_idx] = canonical_idx
    fpairs = cal_d['feature_pairs']
    nf = len(fpairs[0]['canonical'])
    perm = [None] * nf
    for b_idx in range(nf):
        best = max(range(nf), key=lambda src: sum(1 for fp in fpairs if fp['canonical'][src] == fp['sensor_b'][b_idx]))
        perm[b_idx] = best
    assert len(set(perm)) == nf

    def unperm_b(vec):
        res = [0] * nf
        for b_idx, c_idx in enumerate(perm):
            res[c_idx] = vec[b_idx]
        return res

    # Step 2: Recover gain and bias from gain_calibration
    gcal = cal_d['gain_calibration']
    q = cal_d['quantum']
    b_lo, b_hi = cal_d['bias_bounds']
    exp_g_good = len(gcal) - cal_d['gain_faults']
    found_gb = []
    for g in cal_d['gain_options']:
        for b in range(b_lo, b_hi + 1):
            cnt = sum(1 for row in gcal if ((g * row['level'] + b) // q) * q == row['reading'])
            if cnt == exp_g_good:
                found_gb.append((g, b))
    assert len(found_gb) >= 1, f"Gain/bias not found"

    # Step 3: Find models in A and validate against B
    rows_a = a_d['rows']
    rows_b = b_d['rows']
    exp_a_good = len(rows_a) - a_d['bad_count']
    exp_b_good = len(rows_b) - b_d['bad_count']

    Xa = np.array([[1] + r['features'] for r in rows_a], dtype=float)
    Ya = np.array([r['reading'] for r in rows_a], dtype=float)
    Xb = np.array([[1] + unperm_b(r['features']) for r in rows_b], dtype=float)
    Yb = np.array([r['reading'] for r in rows_b], dtype=int)

    def check_model(w):
        if not all(-27 <= int(v) <= 27 for v in w):
            return None
        pa = np.round(Xa @ w).astype(int)
        bad_a = [rows_a[i]['id'] for i in range(len(rows_a)) if pa[i] != rows_a[i]['reading']]
        if len(bad_a) != a_d['bad_count']:
            return None
        mb = np.round(Xb @ w).astype(int)
        for g, b in found_gb:
            pb = ((g * mb + b) // q) * q
            bad_b = [rows_b[i]['id'] for i in range(len(rows_b)) if pb[i] != Yb[i]]
            if len(bad_b) == b_d['bad_count']:
                all_bad = sorted(bad_a + bad_b)
                return f"{','.join(map(str, w))}|{','.join(map(str, perm))}|{g},{b}|{','.join(all_bad)}"
        return None

    # Helper: L1 LP on a subset of rows of A
    def fit_l1_subset(sub_idxs):
        m = len(sub_idxs)
        Xs = Xa[sub_idxs]
        Ys = Ya[sub_idxs]
        c_lp = np.concatenate([np.zeros(nf + 1), np.ones(m)])
        A_ub = np.vstack([np.hstack([Xs, -np.eye(m)]), np.hstack([-Xs, -np.eye(m)])])
        b_ub = np.concatenate([Ys, -Ys])
        bounds = [(-27, 27)] * (nf + 1) + [(0, None)] * m
        res = linprog(c_lp, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method='highs')
        if res.success:
            return np.round(res.x[:nf + 1]).astype(int)
        return None

    # Peel off coherent models in A via L1 LP (typically 2 peels: majority decoy, then genuine!)
    rem_idxs = list(range(len(rows_a)))
    for _ in range(5):
        if len(rem_idxs) < nf + 1: break
        w = fit_l1_subset(rem_idxs)
        if w is None: break
        ans = check_model(w)
        if ans is not None:
            return ans
        # Remove rows matching this alternate model
        preds = np.round(Xa @ w).astype(int)
        rem_idxs = [i for i in rem_idxs if preds[i] != rows_a[i]['reading']]

    # Fallback RANSAC on A
    rng = random.Random(3939)
    for _ in range(15000):
        idxs = rng.sample(range(len(rows_a)), nf + 1)
        A = Xa[idxs]
        if abs(np.linalg.det(A)) < 1e-6: continue
        wf = np.linalg.solve(A, Ya[idxs])
        w = np.round(wf).astype(int)
        if np.max(np.abs(wf - w)) > 1e-4: continue
        ans = check_model(w)
        if ans is not None:
            return ans
    raise ValueError("Ghost Instrument failed")

def solve_adjacent_powers(article):
    data = article['attachments'][0]['json']
    probes = data['probes'] # [x, p^k(x), p^(k+1)(x)]
    target = data['target']
    target_sha = data.get('answer_sha256')
    p_inv = {z: y for _, y, z in probes}
    ans = ','.join(str(p_inv[t]) for t in target)
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_reordered_alphabet(article):
    card, recs = None, None
    for att in article['attachments']:
        if 'card' in att['name']: card = att['json']
        else: recs = att['json']

    # Infer enc_char -> canonical_b32_char
    votes = defaultdict(Counter)
    for ex in card['examples']:
        std = base64.b32encode(bytes.fromhex(ex['raw'])).decode('ascii').rstrip('=')
        enc = ex['encoded']
        if len(std) == len(enc):
            for sc, ec in zip(std, enc):
                votes[ec][sc] += 1
    tr_map = {ec: cnt.most_common(1)[0][0] for ec, cnt in votes.items()}

    # Filter CRC-valid records
    valid = {}
    rec_list = recs if isinstance(recs, list) else recs['records']
    for r in rec_list:
        content = r['content']
        crc_exp = r.get('crc32', r.get('crc'))
        if (zlib.crc32(content.encode('ascii')) & 0xffffffff) == crc_exp:
            valid[r['order']] = content

    full_enc = ''.join(valid[k] for k in sorted(valid))
    b32_s = ''.join(tr_map[c] for c in full_enc)
    b32_s += '=' * ((8 - len(b32_s) % 8) % 8)
    stream = base64.b32decode(b32_s)
    assert len(stream) == card['size'] and hashlib.sha256(stream).hexdigest() == card['archive_sha256']
    m = re.search(r'(\d+)\s+ASCII bytes at zero-based offset\s+(\d+)', article['prompt'])
    length, offset = int(m.group(1)), int(m.group(2))
    return stream[offset:offset+length].decode('ascii')

def solve_overlapping_export(article):
    data = article['attachments'][0]['json']
    recs = data['records'] # [start, rot, frag]
    indices = data['indices']
    target_sha = data.get('answer_sha256')
    m = re.search(r'(\d+)-cell source', article['prompt'].lower())
    L = int(m.group(1))

    for dir_sign in (1, -1):
        src = {}
        ok = True
        for start, rot, frag in recs:
            k = len(frag)
            r = (rot % k) if dir_sign == 1 else ((-rot) % k)
            # If frag was cyclically left-rotated by rot, unrotating right by rot puts original at frag[-rot:] + frag[:-rot]
            unrot = frag[-r:] + frag[:-r] if r else frag
            for i, val in enumerate(unrot):
                pos = (start + i) % L
                if pos in src and src[pos] != val:
                    ok = False; break
                src[pos] = val
            if not ok: break
        if ok and all(i in src for i in indices):
            ans = ','.join(str(src[i]) for i in indices)
            if not target_sha or hashlib.sha256(ans.encode()).hexdigest() == target_sha:
                return ans
    raise ValueError("Overlapping Export failed")

def solve_exponent_ledger(article):
    data = article['attachments'][0]['json']
    p = data['p']
    cal = data['calibration'] # [base, val]
    target = data['target']
    target_sha = data.get('answer_sha256')
    nch = len(cal)

    # Precompute discrete logs for each distinct base in cal
    dlogs = {}
    for g, _ in cal:
        if g not in dlogs:
            tbl = {}
            cur = 1
            for e in range(p - 1):
                tbl[cur] = e
                cur = (cur * g) % p
            dlogs[g] = tbl

    ds = []
    for g, y in cal:
        e = dlogs[g][y]
        ds.append(pow(e, -1, p - 1))

    msg = bytes(pow(val, ds[j % nch], p) for j, val in enumerate(target)).decode('ascii')
    if target_sha:
        assert hashlib.sha256(msg.encode()).hexdigest() == target_sha
    return msg

def solve_causal_order(article):
    data = article['attachments'][0]['json']
    events = data['events']
    n = len(events)
    eidx = {ev: i for i, ev in enumerate(events)}
    prec = data['precedence']
    groups = data['groups']
    target_crc = data['order_crc32']

    nvars = n * n
    def idx(e, p): return e * n + p
    rows_A, lb, ub = [], [], []
    # Bijection
    for e in range(n):
        row = np.zeros(nvars)
        for p in range(n): row[idx(e, p)] = 1.0
        rows_A.append(row); lb.append(1.0); ub.append(1.0)
    for p in range(n):
        row = np.zeros(nvars)
        for e in range(n): row[idx(e, p)] = 1.0
        rows_A.append(row); lb.append(1.0); ub.append(1.0)
    # Precedence: pos[a] - pos[b] <= -1
    for a_nm, b_nm in prec:
        a, b = eidx[a_nm], eidx[b_nm]
        row = np.zeros(nvars)
        for p in range(n):
            row[idx(a, p)] = float(p)
            row[idx(b, p)] = -float(p)
        rows_A.append(row); lb.append(-np.inf); ub.append(-1.0)
    # Group moments
    for g in groups:
        mems = sorted(g['members'])
        r_sum = np.zeros(nvars)
        r_w = np.zeros(nvars)
        for rank, nm in enumerate(mems, start=1):
            e = eidx[nm]
            for p in range(n):
                r_sum[idx(e, p)] = float(p)
                r_w[idx(e, p)] = float(rank * p)
        rows_A.append(r_sum); lb.append(float(g['slot_sum'])); ub.append(float(g['slot_sum']))
        rows_A.append(r_w); lb.append(float(g['weighted'])); ub.append(float(g['weighted']))

    for _ in range(20):
        res = milp(c=np.zeros(nvars), integrality=np.ones(nvars), bounds=Bounds(0, 1), constraints=LinearConstraint(np.array(rows_A), lb, ub))
        assert res.success, f"Causal Order MILP failed: {res.message}"
        x = np.round(res.x).astype(int).reshape(n, n)
        order = [None] * n
        for e in range(n):
            p = int(np.argmax(x[e]))
            order[p] = events[e]
        ans = ','.join(order)
        if (zlib.crc32(ans.encode('ascii')) & 0xffffffff) == target_crc:
            return ans
        # No-good cut
        cut = np.zeros(nvars)
        for e in range(n):
            p = int(np.argmax(x[e]))
            cut[idx(e, p)] = 1.0
        rows_A.append(cut); lb.append(-np.inf); ub.append(float(n - 1))
    raise ValueError("Causal Order failed CRC check")

def solve_subset_transcript(article):
    data = article['attachments'][0]['json']
    weights = data['weights']
    target_sum = data['sum']
    target_chk = data['check']
    target_sha = data.get('answer_sha256')
    n = len(weights)
    m = re.search(r'exactly\s+(\d+)\s+set bits', article['prompt'].lower())
    K = int(m.group(1))
    cubes = [(i + 1) ** 3 for i in range(n)]

    mid = n // 2
    n_l = mid
    n_r = n - mid

    # Build left half table iteratively (O(2^mid) without inner loops!)
    l_cnt = [0]
    l_sum = [0]
    l_chk = [0]
    for i in range(n_l):
        wi, ci = weights[i], cubes[i]
        l_cnt += [c + 1 for c in l_cnt]
        l_sum += [s + wi for s in l_sum]
        l_chk += [k + ci for k in l_chk]

    l_map = {}
    for mask in range(1 << n_l):
        c = l_cnt[mask]
        if c <= K:
            l_map[(c, l_sum[mask], l_chk[mask])] = mask

    # Build right half iteratively and probe l_map
    r_cnt = [0]
    r_sum = [0]
    r_chk = [0]
    for i in range(n_r):
        wi, ci = weights[mid + i], cubes[mid + i]
        r_cnt += [c + 1 for c in r_cnt]
        r_sum += [s + wi for s in r_sum]
        r_chk += [k + ci for k in r_chk]

    for rmask in range(1 << n_r):
        rc = r_cnt[rmask]
        if rc > K: continue
        key = (K - rc, target_sum - r_sum[rmask], target_chk - r_chk[rmask])
        if key in l_map:
            lmask = l_map[key]
            idxs = [i for i in range(n_l) if (lmask >> i) & 1] + [mid + i for i in range(n_r) if (rmask >> i) & 1]
            ans = ','.join(map(str, idxs))
            if not target_sha or hashlib.sha256(ans.encode()).hexdigest() == target_sha:
                return ans
    raise ValueError("Subset Transcript failed")

def solve_congruence_matrix(article):
    data = article['attachments'][0]['json']
    tables = data['tables']
    target_sha = data.get('answer_sha256')
    d = len(tables[0]['rows'][0]) - 1
    rng = random.Random(4343)

    primes = []
    res_by_var = [[] for _ in range(d)]
    for tbl in tables:
        p = tbl['p']
        rows = tbl['rows']
        n = len(rows)
        exp_good = n - 3
        found = None
        for _ in range(1000):
            idxs = rng.sample(range(n), d)
            aug = [rows[k][:] for k in idxs]
            ok = True
            for col in range(d):
                piv = next((r for r in range(col, d) if aug[r][col] % p != 0), None)
                if piv is None: ok = False; break
                aug[col], aug[piv] = aug[piv], aug[col]
                inv = pow(aug[col][col], -1, p)
                aug[col] = [(v * inv) % p for v in aug[col]]
                for r in range(d):
                    if r != col and aug[r][col] != 0:
                        fac = aug[r][col]
                        aug[r] = [(aug[r][c] - fac * aug[col][c]) % p for c in range(d + 1)]
            if not ok: continue
            sol = [aug[r][d] for r in range(d)]
            cnt = sum(1 for row in rows if sum(row[j]*sol[j] for j in range(d)) % p == row[d] % p)
            if cnt == exp_good:
                found = sol; break
        assert found is not None, f"Congruence Matrix failed for p={p}"
        primes.append(p)
        for j in range(d):
            res_by_var[j].append(found[j])

    vals = [int(crt(primes, res_by_var[j])[0]) for j in range(d)]
    ans = ','.join(map(str, vals))
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_alias_notebooks(article):
    from scipy.optimize import linear_sum_assignment
    data = article['attachments'][0]['json']
    locs = data['locations']
    aliases = data['aliases']
    target_sha = data.get('answer_sha256')
    n = len(locs)

    # Cost matrix: 0 if Hamming distance == 11, else 1000 + abs(hd - 11)
    C = np.zeros((n, n), dtype=int)
    for i, (_, asig) in enumerate(aliases):
        for j, (_, lsig) in enumerate(locs):
            hd = sum(a != b for a, b in zip(asig, lsig))
            C[i, j] = 0 if hd == 11 else 1000 + abs(hd - 11)
    r_ind, c_ind = linear_sum_assignment(C)
    assert C[r_ind, c_ind].sum() == 0
    ans = ','.join(locs[j][0] for j in c_ind)
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_archive_of_echoes(article):
    card = None
    frags = []
    for att in article['attachments']:
        if att['name'].endswith('.json'): card = att['json']
        elif att['name'].startswith('fragments/'):
            frags.append(base64.b64decode(att['base64']))

    valid_blocks = [] # (ordinal, parent_tag, crc32, pt_bytes)
    for raw in frags:
        if len(raw) < 8: continue
        for rev in ('A', 'B'):
            if rev == 'A':
                ptag, ordv, plen, crc = struct.unpack('<BBHI', raw[:8])
            else:
                crc, ordv, ptag, plen = struct.unpack('>IBBH', raw[:8])
            if len(raw) != 8 + plen or plen % 2 != 0 or ordv >= 8:
                continue
            mask = (ptag ^ (ordv * 29)) & 0xff
            pay = bytes(b ^ mask for b in raw[8:])
            # RLE expand
            deltas = bytearray()
            ok = True
            for i in range(0, plen, 2):
                cnt, val = (pay[i], pay[i+1]) if rev == 'A' else (pay[i+1], pay[i])
                if cnt == 0:
                    ok = False; break
                deltas.extend([val] * cnt)
            if not ok: continue
            # Undo XOR-delta
            pt = bytearray(len(deltas))
            prev = 0
            for i, d in enumerate(deltas):
                prev ^= d
                pt[i] = prev
            if (zlib.crc32(pt) & 0xffffffff) == crc:
                valid_blocks.append((ordv, ptag, crc, bytes(pt)))

    nblocks = card['blocks']
    term_crc = card['terminal_crc32']
    target_sha = card['archive_sha256']

    # Group by (ordinal, crc_low) for backward DFS from terminal_crc
    by_ord_clow = defaultdict(list)
    for b in valid_blocks:
        by_ord_clow[(b[0], b[2] & 0xff)].append(b)

    term_blocks = [b for b in valid_blocks if b[2] == term_crc and b[0] == (nblocks - 1) % 8]
    # Forward reachability filter: can reach (ord, ptag) from (0, 0) in pos steps?
    reach_fwd = [set() for _ in range(nblocks)]
    for b in valid_blocks:
        if b[0] == 0 and b[1] == 0:
            reach_fwd[0].add(b[2] & 0xff)
    for step in range(1, nblocks):
        ord_s = step % 8
        prev_tags = reach_fwd[step - 1]
        for b in valid_blocks:
            if b[0] == ord_s and b[1] in prev_tags:
                reach_fwd[step].add(b[2] & 0xff)

    found_chain = None
    def dfs_back(step, cur_block, acc):
        nonlocal found_chain
        if found_chain is not None: return
        if step == 0:
            if cur_block[1] == 0:
                chain = list(reversed(acc))
                full = b''.join(b[3] for b in chain)
                if hashlib.sha256(full).hexdigest() == target_sha:
                    found_chain = full
            return
        prev_ord = (step - 1) % 8
        need_clow = cur_block[1]
        if need_clow not in reach_fwd[step - 1]:
            return
        for pb in by_ord_clow[(prev_ord, need_clow)]:
            if step == 1 and pb[1] != 0: continue
            if step > 1 and pb[1] not in reach_fwd[step - 2]: continue
            acc.append(pb)
            dfs_back(step - 1, pb, acc)
            acc.pop()
            if found_chain is not None: return

    for tb in term_blocks:
        dfs_back(nblocks - 1, tb, [tb])
        if found_chain is not None: break
    assert found_chain is not None, "Archive of Echoes failed"
    return found_chain.decode('utf-8')

def solve_blackout_timetable(article):
    import heapq
    gate_d, net_d = None, None
    for att in article['attachments']:
        if 'gate' in att['name']: gate_d = att['json']
        else: net_d = att['json']

    p_lo, p_hi = gate_d['period_range']
    schedules = {}
    for g in gate_d['gates']:
        tag = g['gate']
        obs = g['observations']
        best = (-1, None)
        for p in range(p_lo, p_hi + 1):
            for a in range(p):
                for s in range(1, p):
                    cnt = sum(1 for t, o in obs if (1 if (t - a) % p < s else 0) == o)
                    if cnt > best[0]:
                        best = (cnt, (p, a, s))
        schedules[tag] = best[1]

    nodes = net_d['nodes']
    node_idx = {nm: i for i, nm in enumerate(nodes)}
    start, end = 0, len(nodes) - 1
    cp0, cp1 = node_idx[net_d['checkpoints'][0]], node_idx[net_d['checkpoints'][1]]
    max_e = net_d['energy']
    max_r = net_d['risk']
    deadline = net_d['deadline']
    perm_col = net_d['permit_color']
    perm_disc = net_d['permit_discount']
    chg_fee = net_d['change_fee']

    adj = defaultdict(list)
    all_cols = set()
    for eid, u_nm, v_nm, toll, dur, ene, risk, col, gtag in net_d['edges']:
        u, v = node_idx[u_nm], node_idx[v_nm]
        per, pha, osp = schedules[gtag]
        adj[u].append((eid, v, toll, dur, ene, risk, col, per, pha, osp))
        all_cols.add(col)
    col_list = sorted(all_cols)
    col_bit = {c: (1 << i) for i, c in enumerate(col_list)}
    full_col_mask = (1 << len(col_list)) - 1

    pq = [(0, 0, (nodes[start],), '', start, 0, 0, 0, -1, 0, 0)]
    pareto = defaultdict(list)
    route_ans = None
    while pq:
        cost, t, path, vid, u, cp, vused, cmask, lcol, ene, rsk = heapq.heappop(pq)
        key = (u, cp, vused, cmask, lcol)
        if any(pt <= t and pe <= ene and pr <= rsk for pt, pe, pr in pareto[key]):
            continue
        pareto[key].append((t, ene, rsk))
        if u == end and cp == 2 and vused == 1 and cmask == full_col_mask:
            route_ans = f"{'>'.join(path)}|{vid}|{cost}|{t}"
            break
        for eid, v, toll, dur, de, dr, col, per, pha, osp in adj[u]:
            ne, nr = ene + de, rsk + dr
            if ne > max_e or nr > max_r: continue
            rem = (t - pha) % per
            dep = t if rem < osp else t + (per - rem)
            arr = dep + dur
            if arr > deadline: continue
            ncp = cp
            if cp == 0 and v == cp0: ncp = 1
            elif cp == 1 and v == cp1: ncp = 2
            ncmask = cmask | col_bit[col]
            cf = chg_fee if (lcol != -1 and lcol != col) else 0
            npath = path + (nodes[v],)
            heapq.heappush(pq, (cost + toll + cf, arr, npath, vid, v, ncp, vused, ncmask, col, ne, nr))
            if cp >= 1 and vused == 0 and col == perm_col:
                dtoll = max(0, toll - perm_disc)
                heapq.heappush(pq, (cost + dtoll + cf, arr, npath, eid, v, ncp, 1, ncmask, col, ne, nr))
    assert route_ans is not None, "Blackout Timetable route failed"
    sched_str = ';'.join(f"{tag}:{schedules[tag][0]},{schedules[tag][1]},{schedules[tag][2]}" for tag in sorted(schedules))
    return f"{sched_str}|{route_ans}"

def solve_hidden_dendrite(article):
    data = article['attachments'][0]['json']
    leaves = data['leaves']
    reps = data['replicates']

    pair_vals = defaultdict(list)
    for a, b, h in reps:
        k = (a, b) if a < b else (b, a)
        pair_vals[k].append(h)

    by_h = defaultdict(list)
    for (a, b), vals in pair_vals.items():
        h = Counter(vals).most_common(1)[0][0]
        by_h[h].append((a, b))

    # Union-Find to reconstruct binary merges in increasing height order
    parent = {l: l for l in leaves}
    members = {l: {l} for l in leaves}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    merges = []
    for h in sorted(by_h.keys()):
        merged_root = None
        for a, b in by_h[h]:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra
                members[ra] |= members[rb]
                merged_root = ra
        if merged_root is not None:
            merges.append((h, sorted(members[merged_root])))
    assert len(merges) == len(leaves) - 1, f"Expected {len(leaves)-1} merges, got {len(merges)}"
    return ';'.join(f"{h}:{','.join(ms)}" for h, ms in merges)

def solve_clockwork_labyrinth(article):
    import heapq
    data = article['attachments'][0]['json']
    grid = data['rows']
    H, W = len(grid), len(grid[0])
    t_lim = data['time_limit']

    sr = sc = er = ec = None
    for r in range(H):
        for c in range(W):
            if grid[r][c] == 'S': sr, sc = r, c
            elif grid[r][c] == 'X': er, ec = r, c

    # Key/door state: 3 trits packed as k0 + 3*k1 + 9*k2 (0..26)
    # 0 = uncollected, 1 = held, 2 = door opened
    # Goal: kd == 26 (all 2) and sw == 15 (all 4 bits set)
    # Wait: pack (r, c, kd, sw, t_mod5) into a single integer key for super fast dict lookup!
    key_idx = {'a': 0, 'b': 1, 'c': 2}
    door_idx = {'A': 0, 'B': 1, 'C': 2}
    sw_bit = {'1': 1, '2': 2, '3': 4, '4': 8}
    pow3 = (1, 3, 9)

    moves = [('D', 1, 0), ('L', 0, -1), ('R', 0, 1), ('U', -1, 0), ('W', 0, 0)]

    # Best (time, path) per state (r, c, kd, sw, t%5)
    # Note: since Dijkstra pops by (time, path), first pop of any state is optimal!
    pq = [(0, '', sr, sc, 0, 0)]
    visited = set()

    while pq:
        t, path, r, c, kd, sw = heapq.heappop(pq)
        if r == er and c == ec and kd == 26 and sw == 15:
            return f"{t}|{path}"
        st = ((((r * W + c) * 27 + kd) * 16 + sw) * 5) + (t % 5)
        if st in visited:
            continue
        visited.add(st)

        for mch, dr, dc in moves:
            if mch == 'W':
                nt = t + 1
                if nt > t_lim: continue
                nst = ((((r * W + c) * 27 + kd) * 16 + sw) * 5) + (nt % 5)
                if nst not in visited:
                    heapq.heappush(pq, (nt, path + 'W', r, c, kd, sw))
                continue
            nr, nc = r + dr, c + dc
            if not (0 <= nr < H and 0 <= nc < W): continue
            cell = grid[nr][nc]
            if cell == '#': continue
            nt = t + (3 if cell == '~' else 1)
            if nt > t_lim: continue

            nkd, nsw = kd, sw
            if cell == '!':
                if sw != 15: continue
            elif cell == '%':
                if (sw & 5) != 5: continue  # bits 1 and 3 -> 1 | 4 = 5
            elif cell == '?':
                if (nt % 5) not in (0, 1): continue
            elif cell == 'X':
                if kd != 26 or sw != 15: continue
            elif cell in key_idx:
                ki = key_idx[cell]
                st_k = (kd // pow3[ki]) % 3
                if st_k == 0:
                    nkd = kd + pow3[ki]
            elif cell in door_idx:
                di = door_idx[cell]
                st_d = (kd // pow3[di]) % 3
                if st_d == 0:
                    continue  # locked, no key!
                elif st_d == 1:
                    nkd = kd + pow3[di]  # consume key, open permanently
            elif cell in sw_bit:
                nsw = sw ^ sw_bit[cell]

            nst = ((((nr * W + nc) * 27 + nkd) * 16 + nsw) * 5) + (nt % 5)
            if nst not in visited:
                heapq.heappush(pq, (nt, path + mch, nr, nc, nkd, nsw))

    raise ValueError("Clockwork Labyrinth failed")

def solve_mixed_radix(article):
    data = article['attachments'][0]['json']
    bases = data['bases']
    probes = data['probes']
    target = data['target']
    target_sha = data.get('answer_sha256')
    n = len(bases)

    def to_digits(x):
        ds = []
        for b in bases:
            ds.append(x % b)
            x //= b
        return ds

    probe_ds = [(to_digits(x), exp) for x, exp in probes]
    perm = [None] * n # exported[j] = d[perm[j]]
    for j in range(n):
        cands = [src for src in range(n) if all(d[src] == exp[j] for d, exp in probe_ds)]
        assert len(cands) == 1, f"Mixed Radix slot {j} cands={cands}"
        perm[j] = cands[0]

    unp = [0] * n
    for j, src in enumerate(perm):
        unp[src] = target[j]
    val = 0
    mult = 1
    for d, b in zip(unp, bases):
        val += d * mult
        mult *= b
    ans = str(val)
    if target_sha:
        assert hashlib.sha256(ans.encode()).hexdigest() == target_sha
    return ans

def solve_relative_datum(article):
    import itertools
    from fractions import Fraction
    from collections import deque
    rng_d, ctrl_d = None, None
    for att in article['attachments']:
        if 'range' in att['name']: rng_d = att['json']
        else: ctrl_d = att['json']

    scales = ctrl_d['scales']
    gen_pp = ctrl_d['genuine_per_pair']
    gframe = ctrl_d['global_frame']

    # Generate all 48 3x3 signed permutation matrices
    sp_mats = []
    for perm in itertools.permutations([0, 1, 2]):
        for signs in itertools.product([-1, 1], repeat=3):
            M = np.zeros((3, 3), dtype=int)
            for r in range(3):
                M[r, perm[r]] = signs[r]
            sp_mats.append(M)

    # Distinct rational ratios r = sa / sb
    ratios = sorted({Fraction(sa, sb) for sa in scales for sb in scales})

    by_pair = defaultdict(list)
    for t in ctrl_d['ties']:
        by_pair[(t['a'], t['b'])].append(t)

    # For each pair (fa, fb), find exact affine map b = M_ab * a + t_ab where M_ab = ratio * Q (exact Fraction)
    rel_adj = defaultdict(list)
    bad_ctrl_ids = []
    for (fa, fb), ties in by_pair.items():
        found = None
        for r in ratios:
            num, den = r.numerator, r.denominator
            for Q in sp_mats:
                # num * (Q @ a) - den * b should be constant (= -den * t_ab)
                votes = Counter()
                for t in ties:
                    av = np.array(t['a_local'], dtype=int)
                    bv = np.array(t['b_local'], dtype=int)
                    diff = tuple(int(x) for x in (den * bv - num * (Q @ av)))
                    votes[diff] += 1
                diff_vec, cnt = votes.most_common(1)[0]
                if cnt == gen_pp:
                    # b = (num/den) * Q @ a + diff_vec / den
                    found = (r, Q, tuple(Fraction(x, den) for x in diff_vec))
                    break
            if found: break
        assert found is not None, f"Relative Datum pair ({fa},{fb}) failed"
        r, Q, tv = found
        # Record bad ties
        M_f = np.array([[r * int(Q[i, j]) for j in range(3)] for i in range(3)], dtype=object)
        for t in ties:
            av = [Fraction(x) for x in t['a_local']]
            bv = [Fraction(x) for x in t['b_local']]
            pred = [sum(M_f[i, j] * av[j] for j in range(3)) + tv[i] for i in range(3)]
            if pred != bv:
                bad_ctrl_ids.append(t['id'])
        # Store both directions: a -> b is (M_f, tv), b -> a is (M_f^-1, -M_f^-1 * tv)
        M_inv = np.array([[Fraction(1, r) * int(Q.T[i, j]) for j in range(3)] for i in range(3)], dtype=object)
        tv_inv = [-sum(M_inv[i, j] * tv[j] for j in range(3)) for i in range(3)]
        rel_adj[fa].append((fb, M_f, list(tv)))
        rel_adj[fb].append((fa, M_inv, tv_inv))

    # BFS from gframe to find global = M_g[f] * local + t_g[f]
    # Note: if we know g = M_u * u + t_u, and edge u -> v gives v = M_uv * u + t_uv (so u = M_vu * v + t_vu):
    # Wait: rel_adj[u] has (v, M_uv, t_uv) meaning v = M_uv * u + t_uv, and rel_adj[v] has (u, M_vu, t_vu) meaning u = M_vu * v + t_vu!
    # So g = M_u * (M_vu * v + t_vu) + t_u = (M_u @ M_vu) * v + (M_u @ t_vu + t_u)!
    I3 = np.array([[Fraction(1 if i == j else 0) for j in range(3)] for i in range(3)], dtype=object)
    glob_map = {gframe: (I3, [Fraction(0)] * 3)}
    q = deque([gframe])
    while q:
        u = q.popleft()
        Mu, tu = glob_map[u]
        for v, M_uv, t_uv in rel_adj[u]:
            if v in glob_map: continue
            # Find inverse edge v -> u
            M_vu, t_vu = next((m, t) for w, m, t in rel_adj[v] if w == u)
            Mv = np.array([[sum(Mu[i, k] * M_vu[k, j] for k in range(3)) for j in range(3)] for i in range(3)], dtype=object)
            tv = [sum(Mu[i, k] * t_vu[k] for k in range(3)) + tu[i] for i in range(3)]
            glob_map[v] = (Mv, tv)
            q.append(v)

    assert len(glob_map) == len(ctrl_d['frames'])

    # Transform all range stations to global coords (must be exact integers!)
    granges = []
    for st in rng_d['stations']:
        M, t = glob_map[st['frame']]
        loc = [Fraction(x) for x in st['local']]
        g = [sum(M[i, j] * loc[j] for j in range(3)) + t[i] for i in range(3)]
        assert all(c.denominator == 1 for c in g)
        granges.append((st['id'], g[0].numerator, g[1].numerator, g[2].numerator, st['squared_range']))

    gen_r = rng_d['genuine_ranges']
    b_lo, b_hi = rng_d['bounds']
    rng = random.Random(4646)
    nr = len(granges)
    best = (0, None)
    for _ in range(5000):
        idxs = rng.sample(range(nr), 4)
        _, x0, y0, z0, r0 = granges[idxs[0]]
        A = []
        rhs = []
        c0 = x0*x0 + y0*y0 + z0*z0 - r0
        for idx in idxs[1:]:
            _, xi, yi, zi, ri = granges[idx]
            A.append([2*(xi - x0), 2*(yi - y0), 2*(zi - z0)])
            rhs.append(xi*xi + yi*yi + zi*zi - ri - c0)
        A = np.array(A, dtype=float)
        if abs(np.linalg.det(A)) < 1e-6: continue
        sol = np.linalg.solve(A, np.array(rhs, dtype=float))
        bx, by, bz = int(round(sol[0])), int(round(sol[1])), int(round(sol[2]))
        if max(abs(sol[0]-bx), abs(sol[1]-by), abs(sol[2]-bz)) > 1e-3: continue
        if not (b_lo <= bx <= b_hi and b_lo <= by <= b_hi and b_lo <= bz <= b_hi): continue
        cnt = sum(1 for _, gx, gy, gz, rr in granges if (bx-gx)**2 + (by-gy)**2 + (bz-gz)**2 == rr)
        if cnt > best[0]:
            best = (cnt, (bx, by, bz))
            if cnt == gen_r:
                break
    assert best[0] == gen_r, f"Relative Datum beacon failed: best={best}"
    bx, by, bz = best[1]
    bad_r_ids = sorted(sid for sid, gx, gy, gz, rr in granges if (bx-gx)**2 + (by-gy)**2 + (bz-gz)**2 != rr)
    return f"{bx},{by},{bz}|{','.join(sorted(bad_ctrl_ids))}|{','.join(bad_r_ids)}"

def solve_twelve_notices(article):
    data = article['attachments'][0]['json']
    p = 10007
    cal = data['calibration'] # [dev, t, local]
    logs = data['logs']       # [dev, eid, local]
    target_sha = data.get('answer_sha256')

    by_dev = defaultdict(list)
    for dev, t, loc in cal:
        by_dev[dev].append((t, loc))

    clocks = {}
    for dev, pts in by_dev.items():
        best = (-1, None)
        for a in range(2, 8):
            bs = [(loc - a * t) % p for t, loc in pts]
            b, cnt = Counter(bs).most_common(1)[0]
            if cnt > best[0]:
                best = (cnt, (a, b))
        clocks[dev] = best[1]

    # Recover ticks for each event ID
    ev_ticks = defaultdict(list)
    for dev, eid, loc in logs:
        a, b = clocks[dev]
        t = ((loc - b) * pow(a, -1, p)) % p
        if 1000 <= t <= 4000:
            ev_ticks[eid].append(t)

    # Filter true events (appearing on several clocks at the same global tick)
    for min_cnt in (3, 2, 4):
        evs = []
        for eid, ts in ev_ticks.items():
            t_mode, cnt = Counter(ts).most_common(1)[0]
            if cnt >= min_cnt:
                evs.append((t_mode, eid))
        evs.sort()
        ans = ','.join(eid for _, eid in evs)
        if not target_sha or hashlib.sha256(ans.encode()).hexdigest() == target_sha:
            return ans
    raise ValueError("The Twelve Notices failed")

def solve_weighted_syntax(article):
    data = article['attachments'][0]['json']
    syms = data['symbols']
    terms = data['terminals']
    lcost = data['leaf_costs']
    rules = data['rules'] # [P, L, R, cost]
    root = data['root']
    n = len(terms)
    INF = 10**18

    # dp[i][j][S] = (cost, tree_str)
    dp = [[{s: (INF, '') for s in syms} for _ in range(n + 1)] for _ in range(n)]
    for i in range(n):
        ti = terms[i]
        for s in syms:
            dp[i][i + 1][s] = (lcost[s][ti], f"{s}({ti})")

    for length in range(2, n + 1):
        for i in range(n - length + 1):
            j = i + length
            cell = dp[i][j]
            for k in range(i + 1, j):
                left_c = dp[i][k]
                right_c = dp[k][j]
                for P, L, R, rc in rules:
                    cl, sl = left_c[L]
                    cr, sr = right_c[R]
                    c = rc + cl + cr
                    cur_c, cur_s = cell[P]
                    if c < cur_c:
                        cell[P] = (c, f"{P}({sl},{sr})")
                    elif c == cur_c:
                        cand = f"{P}({sl},{sr})"
                        if cand < cur_s:
                            cell[P] = (c, cand)

    opt_c, opt_s = dp[0][n][root]
    return f"{opt_c}|{opt_s}"

SOLVERS = {
    'Cipher Cages': solve_cipher_cages,
    'Split Codeword': solve_split_codeword,
    'Drift Register': solve_drift_register,
    'Interference Spectrum': solve_interference_spectrum,
    'Residue Mirror': solve_residue_mirror,
    'Lane Permutation': solve_lane_permutation,
    'Spectrum Card': solve_spectrum_card,
    'Threefold Budget': solve_threefold_budget,
    'Unglossed Register': solve_unglossed_register,
    'Stripe Morgue': solve_stripe_morgue,
    'Phantom Choir: Detuned Pilot': solve_phantom_choir,
    'Resonance Kernel': solve_resonance_kernel,
    'Twofold Inventory': solve_twofold_inventory,
    'Single-Pass Itinerary': solve_single_pass_itinerary,
    'Projective Alphabet': solve_projective_alphabet,
    'Trellis Echo': solve_trellis_echo,
    'State Echo': solve_state_echo,
    'Anonymous Landmarks': solve_anonymous_landmarks,
    'Sable Grammar: Fractured Dialects': solve_sable_grammar,
    'Triangular Function': solve_triangular_function,
    'Reservoir Relay': solve_reservoir_relay,
    'Trajectory Forge': solve_trajectory_forge,
    'Column Cipher': solve_column_cipher,
    'Anonymous Scans': solve_anonymous_scans,
    'Interaction Ghost': solve_interaction_ghost,
    'Projection Calc': solve_projection_calc,
    'Ivory Mosaic: Missing Runs': solve_ivory_mosaic,
    'Violet Transit: Curfew Network': solve_violet_transit,
    'Fracture Plane': solve_fracture_plane,
    'Anisotropic Survey': solve_anisotropic_survey,
    'Circular Bloom: Repeated Islands': solve_circular_bloom,
    'Perspective Survey': solve_perspective_survey,
    'Road Time Audit': solve_road_time_audit,
    'Fragmented Seating': solve_fragmented_seating,
    'Sequence Alignment': solve_sequence_alignment,
    'Scarred Inscription': solve_scarred_inscription,
    'Serial Operators': solve_serial_operators,
    'Oblique Datum': solve_oblique_datum,
    'Copper Ledger: Split Settlement': solve_copper_ledger,
    'Erased Stripes': solve_erased_stripes,
    'Cold Constellation: Twin Plates': solve_cold_constellation,
    'Feedback Alphabet': solve_feedback_alphabet,
    'Glass Orchard: False Plates': solve_glass_orchard,
    'Coupled Placement': solve_coupled_placement,
    'Drifted Public Clocks': solve_drifted_public_clocks,
    'Latent Channel': solve_latent_channel,
    'Black Pendulum: Phantom Clock': solve_black_pendulum,
    'Serpentine Film': solve_serpentine_film,
    'Red Dispatch: Shared Rig': solve_red_dispatch,
    'Line of Sight': solve_line_of_sight,
    'Numbered Shares': solve_numbered_shares,
    'Carry Cipher': solve_carry_cipher,
    'Signed Road Register': solve_signed_road_register,
    'Phase Mesh': solve_phase_mesh,
    'Mutual Preference': solve_mutual_preference,
    'Quiet Carrier: Overlapping Frames': solve_quiet_carrier,
    'Root Register': solve_root_register,
    'Circular Multiplication': solve_circular_multiplication,
    'Two Half-Rounds': solve_two_half_rounds,
    'Polyform Foundry': solve_polyform_foundry,
    'Factory Interlock': solve_factory_interlock,
    'Last Logbook: Anonymous Media': solve_last_logbook,
    'Rotated Bit Bus': solve_rotated_bit_bus,
    'Residue Chronicle': solve_residue_chronicle,
    'Fractional Press': solve_fractional_press,
    'Walking Survey': solve_walking_survey,
    'Unwritten Parities': solve_unwritten_parities,
    'Mosaic of Salt: Damaged Tesserae': solve_mosaic_of_salt,
    'Balanced Severance': solve_balanced_severance,
    'Meridian Ash: Broken Datum': solve_meridian_ash,
    'State Bus': solve_state_bus,
    'Matching Vault': solve_matching_vault,
    'Composite Register': solve_composite_register,
    'Network Projection': solve_network_projection,
    'Prism Matrix': solve_prism_matrix,
    'Feedback Cell': solve_feedback_cell,
    'Sealed Cargo': solve_sealed_cargo,
    'Ghost Instrument: Coupled Sensors': solve_ghost_instrument,
    'Adjacent Powers': solve_adjacent_powers,
    'Reordered Alphabet': solve_reordered_alphabet,
    'Overlapping Export': solve_overlapping_export,
    'Exponent Ledger': solve_exponent_ledger,
    'Causal Order': solve_causal_order,
    'Subset Transcript': solve_subset_transcript,
    'Congruence Matrix': solve_congruence_matrix,
    'Alias Notebooks': solve_alias_notebooks,
    'Archive of Echoes: Broken Directory': solve_archive_of_echoes,
    'Blackout Timetable': solve_blackout_timetable,
    'Hidden Dendrite': solve_hidden_dendrite,
    'Locked Circuit: Clockwork Labyrinth': solve_clockwork_labyrinth,
    'Mixed Radix': solve_mixed_radix,
    'Relative Datum': solve_relative_datum,
    'The Twelve Notices': solve_twelve_notices,
    'Weighted Syntax': solve_weighted_syntax,
}


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else 'Sable_Waypoint.png'
    texts, astr = load_png_chunks(path)
    dispatch = recover_initial_dispatch(path, texts['field-record'])
    arch = texts['archive-record']
    domain = arch['domain']
    count = arch['count']

    prev = dispatch
    for seq in range(1, count + 1):
        html = decrypt_stage(astr, domain, seq, prev)
        if seq == count:
            print(html.strip())
            return
        arts = parse_bulletin(html)
        prev = '\n'.join(SOLVERS[a['title']](a) for a in arts)

if __name__ == '__main__':
    main()
