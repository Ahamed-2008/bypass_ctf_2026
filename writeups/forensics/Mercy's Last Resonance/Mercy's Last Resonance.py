#!/usr/bin/env python3
"""Solver for the Mercy's Last Resonance audio CTF challenge.

Usage:
    python3 "Mercy's Last Resonance.py" [wav_path]

The default input is Mercys_Last_Resonance(2).wav in the current directory.
The solver decodes every layer and writes selected evidence artifacts under
evidence/mercy/ next to this script.
"""
import collections
import copy
import hashlib
import hmac
import itertools
import json
import re
import sys
import wave
import zlib
from fractions import Fraction
from pathlib import Path

import numpy as np

DEFAULT_WAV = "Mercys_Last_Resonance(2).wav"
WAV_PATH = Path(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_WAV)
OUT_DIR = Path(__file__).resolve().parent / "evidence" / "mercy"
OUT_DIR.mkdir(parents=True, exist_ok=True)

SR = 24000
Q = 257
LATTICE = [1, 16, 256, 4096]


def read_mrcy_register(wav_path):
    """Extract the challenge parameter JSON from the WAV's MRCY chunk."""
    data = Path(wav_path).read_bytes()
    assert data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    pos = 12
    while pos + 8 <= len(data):
        chunk_id = data[pos:pos + 4]
        size = int.from_bytes(data[pos + 4:pos + 8], "little")
        if chunk_id == b"MRCY":
            return json.loads(data[pos + 8:pos + 8 + size])
        pos += 8 + size + (size & 1)
    raise ValueError("MRCY chunk not found")


def compact_json(obj):
    return json.dumps(obj, separators=(",", ":"))


def hmac_decrypt(key, ciphertext):
    blocks = (len(ciphertext) + 31) // 32
    stream = b"".join(
        hmac.new(key, i.to_bytes(4, "big"), hashlib.sha256).digest()
        for i in range(blocks)
    )
    return bytes(a ^ b for a, b in zip(ciphertext, stream))


# ---------------------------------------------------------------------------
# Layer 1: chirp pages -> Reed-Solomon repair -> zlib archive
# ---------------------------------------------------------------------------

def decode_symbol(L, R, invert=False):
    z = L + 1j * R
    if invert:
        z = np.conj(z)
    phase = np.unwrap(np.angle(z))
    freq = np.diff(phase) * SR / (2 * np.pi)
    slope, base = np.polyfit(np.arange(95), freq[:95], 1)
    a = int(round((base - 700) / 320))
    b = int(round(slope * 96 / 250))
    return 17 * a + b


def decode_layer1(stereo, register):
    """Recover and RS-repair the chirp pages, then inflate the archive."""
    symbols_per_page = register["symbols_per_page"]
    symbol_frames = register["symbol_frames"]
    page_count = register["page_count"]
    pilot = register["pilot"]
    radix = register["page_index_radix"]
    coefficient_count = register["coefficient_count"]
    compressed_bytes = register["compressed_bytes"]
    assert register["field"] == Q

    pages = {}
    for page_pos in range(page_count):
        start = page_pos * symbols_per_page * symbol_frames
        normal = decode_symbol(stereo[start:start + symbol_frames, 0],
                               stereo[start:start + symbol_frames, 1], False)
        invert = normal != pilot
        if invert:
            assert decode_symbol(stereo[start:start + symbol_frames, 0],
                                 stereo[start:start + symbol_frames, 1],
                                 True) == pilot
        symbols = []
        for k in range(symbols_per_page):
            s = start + k * symbol_frames
            symbols.append(decode_symbol(stereo[s:s + symbol_frames, 0],
                                         stereo[s:s + symbol_frames, 1],
                                         invert))
        page_index = symbols[1] + radix * symbols[2]
        assert 0 <= page_index < page_count and page_index not in pages
        pages[page_index] = symbols[3:]
    assert sorted(pages) == list(range(page_count))

    def decode_rs(obs):
        n, k = symbols_per_page - 3, coefficient_count
        xs = list(range(1, n + 1))
        ys = [int(v) % Q for v in obs]

        def inv(a):
            return pow(int(a) % Q, Q - 2, Q)

        weights = []
        for i in range(n):
            d = 1
            for j in range(n):
                if i != j:
                    d = d * (xs[i] - xs[j]) % Q
            weights.append(inv(d))

        syndromes = []
        for r in range(n - k):
            syndromes.append(sum(
                ys[i] * weights[i] * pow(xs[i], r, Q) for i in range(n)
            ) % Q)

        if all(s == 0 for s in syndromes):
            corrected = ys[:]
        else:
            C, B, L = [1], [1], 0
            m, b = 1, 1
            for nn in range(len(syndromes)):
                d = syndromes[nn]
                for i in range(1, L + 1):
                    d = (d + C[i] * syndromes[nn - i]) % Q
                if d == 0:
                    m += 1
                else:
                    T = C[:]
                    coef = d * inv(b) % Q
                    if len(C) < len(B) + m:
                        C += [0] * (len(B) + m - len(C))
                    for j in range(len(B)):
                        C[j + m] = (C[j + m] - coef * B[j]) % Q
                    if 2 * L <= nn:
                        L = nn + 1 - L
                        B, b, m = T, d, 1
                    else:
                        m += 1
            C = C[:L + 1]

            error_pos = []
            for i, x in enumerate(xs):
                ix = inv(x)
                v = 0
                for c in reversed(C):
                    v = (v * ix + c) % Q
                if v == 0:
                    error_pos.append(i)
            assert len(error_pos) == L

            M = [[pow(xs[pos], r, Q) for pos in error_pos] + [syndromes[r]]
                 for r in range(L)]
            for col in range(L):
                piv = next(r for r in range(col, L) if M[r][col] % Q)
                M[col], M[piv] = M[piv], M[col]
                iv = inv(M[col][col])
                M[col] = [(v * iv) % Q for v in M[col]]
                for r in range(L):
                    if r != col and M[r][col] % Q:
                        fac = M[r][col] % Q
                        M[r] = [(M[r][c] - fac * M[col][c]) % Q
                                for c in range(L + 1)]
            corrected = ys[:]
            for pos, aj in zip(error_pos, [M[i][L] for i in range(L)]):
                delta = aj * inv(weights[pos]) % Q
                corrected[pos] = (corrected[pos] - delta) % Q
            for r in range(n - k):
                assert sum(corrected[i] * weights[i] * pow(xs[i], r, Q)
                           for i in range(n)) % Q == 0

        # Interpolate degree < 24 polynomial from the first 24 corrected values.
        M = [[pow(xs[i], j, Q) for j in range(k)] + [corrected[i]]
             for i in range(k)]
        for col in range(k):
            piv = next(r for r in range(col, k) if M[r][col] % Q)
            M[col], M[piv] = M[piv], M[col]
            iv = inv(M[col][col])
            M[col] = [(v * iv) % Q for v in M[col]]
            for r in range(k):
                if r != col and M[r][col] % Q:
                    fac = M[r][col] % Q
                    M[r] = [(M[r][c] - fac * M[col][c]) % Q
                            for c in range(k + 1)]
        coeffs = [M[i][k] for i in range(k)]
        for i, x in enumerate(xs):
            v = 0
            for c in reversed(coeffs):
                v = (v * x + c) % Q
            assert v == corrected[i]
        return coeffs

    stream = []
    for idx in range(page_count):
        stream.extend(decode_rs(pages[idx]))
    assert all(0 <= v <= 255 for v in stream)
    archive = zlib.decompress(bytes(stream[:compressed_bytes]))
    return json.loads(archive), archive


# ---------------------------------------------------------------------------
# Layer 2: 240 receiver passes -> calibration -> MIMO deconvolution
# ---------------------------------------------------------------------------

def apply_wiring(arr, wiring):
    swap, s1, s2 = wiring
    if not swap:
        return np.stack([s1 * arr[:, 0], s2 * arr[:, 1]], axis=1)
    return np.stack([s1 * arr[:, 1], s2 * arr[:, 0]], axis=1)


def parse_passes(tail, sync):
    block = 8369
    wirings = [(swap, s1, s2) for swap in (0, 1)
               for s1 in (1, -1) for s2 in (1, -1)]
    passes = {}
    assert len(tail) == 240 * block
    for pi in range(240):
        raw = tail[pi * block:(pi + 1) * block]
        found = None
        for wiring in wirings:
            corrected = apply_wiring(raw, wiring)
            for lag in range(32):
                if not np.array_equal(corrected[lag:lag + 11], sync):
                    continue
                address = corrected[lag + 11:lag + 13]
                bank = receiver = None
                for cand in range(24):
                    if 1000 + 73 * cand == address[0, 0] and \
                       400 + 31 * cand == address[1, 1]:
                        bank = cand
                for cand in range(32):
                    if -700 - 41 * cand == address[0, 1] and \
                       -1200 - 13 * cand == address[1, 0]:
                        receiver = cand
                assert bank is not None and receiver is not None
                assert found is None
                found = (wiring, lag, bank, receiver, corrected)
        assert found is not None
        wiring, lag, bank, receiver, corrected = found
        assert np.all(corrected[:lag] == 0)
        assert np.all(corrected[lag + 133 + 8192:] == 0)
        passes[(bank, receiver)] = {
            "pass_index": pi, "wiring": wiring, "lag": lag,
            "corrected": corrected,
        }
    assert len(passes) == 240
    return passes


def recover_channel_and_observation(passes, meta):
    """Return bank channel taps M[b][r,t,s] and receiver observations Y, masks."""
    erased = np.array(meta["acquisition"]["observation"]["erased_iq"],
                      dtype=np.int64)
    channels = []
    observations = []
    live_masks = []
    for bank in range(24):
        cb = np.zeros((10, 3, 8), dtype=np.complex128)
        yb = np.zeros((10, 8192), dtype=np.complex128)
        lb = np.zeros((10, 8192), dtype=bool)
        for receiver in range(10):
            info = passes[(bank, receiver)]
            corrected, lag = info["corrected"], info["lag"]

            # Majority of three calibration replicas removes one damaged sample
            # per source/receiver.
            cal = corrected[lag + 13:lag + 133].reshape(8, 3, 5, 2)
            out = np.zeros((8, 5, 2), dtype=np.int64)
            for s in range(8):
                for f in range(5):
                    for c in range(2):
                        vals, counts = np.unique(cal[s, :, f, c],
                                                 return_counts=True)
                        out[s, f, c] = vals[np.argmax(counts)]
            assert np.all(out[:, 3:, :] == 0)
            assert np.all(out[:, :3, :] % 2500 == 0)
            q = out[:, :3, :] // 2500          # source x tap x IQ
            cb[receiver] = (q[:, :, 0] + 1j * q[:, :, 1]).T

            obs = corrected[lag + 133:lag + 133 + 8192]
            lb[receiver] = ~np.all(obs == erased, axis=1)
            yb[receiver] = obs[:, 0] + 1j * obs[:, 1]
        channels.append(cb)
        observations.append(yb)
        live_masks.append(lb)
    return channels, observations, live_masks


def deconvolve_all(channels, observations, live_masks):
    """Solve Y_r[n] = sum_t sum_s M_t[r,s] S_s[n-t] for all 24 banks."""
    result = []
    for bank in range(24):
        C = channels[bank]
        Y = observations[bank]
        L = live_masks[bank]
        M0, M1, M2 = C[:, 0, :], C[:, 1, :], C[:, 2, :]
        S = np.zeros((8, 8192), dtype=np.complex128)
        cache = {}
        for n in range(8192):
            mask = L[:, n]
            assert int(mask.sum()) >= 8
            key = mask.tobytes()
            if key not in cache:
                cache[key] = np.linalg.pinv(M0[mask, :])
            rhs = Y[:, n].copy()
            if n >= 1:
                rhs -= M1 @ S[:, n - 1]
            if n >= 2:
                rhs -= M2 @ S[:, n - 2]
            x = cache[key] @ rhs[mask]
            xr = np.round(x.real) + 1j * np.round(x.imag)
            assert np.max(np.abs(x - xr)) < 1e-4
            S[:, n] = xr
            pred = M0 @ xr
            if n >= 1:
                pred += M1 @ S[:, n - 1]
            if n >= 2:
                pred += M2 @ S[:, n - 2]
            assert np.max(np.abs(pred[mask] - Y[mask, n])) < 1e-6
        result.append(S)
    return result


# ---------------------------------------------------------------------------
# Sweep polynomial recovery and intersection register
# ---------------------------------------------------------------------------

def fit_sweep_banks(source_signals):
    n = np.arange(8191)
    x = n / 8192.0
    banks = []
    for b in range(24):
        S = source_signals[b]
        alive = (np.abs(S[:, :-1]) > 0) & (np.abs(S[:, 1:]) > 0)
        f = np.angle(S[:, 1:] * np.conj(S[:, :-1])) * SR / (2 * np.pi)
        if b < 8:
            mode, degree, rhos = "Q", 2, [0]
        elif b < 16:
            mode, degree, rhos = "C", 3, [0]
        else:
            mode, degree, rhos = "R", 3, [1, 2, 3]

        best = None
        for clock in range(-3, 4):
            for rho in rhos:
                u = x + clock * x * (1 - x) / 16.0
                y = f * (1 + rho * u / 4.0)
                X = np.stack([u ** k for k in range(degree + 1)], axis=1)
                coefs = []
                mse_total = 0.0
                for s in range(8):
                    m = alive[s] & np.isfinite(f[s])
                    c, *_ = np.linalg.lstsq(X[m], y[s][m], rcond=None)
                    cint = (np.round(c / np.array(LATTICE[:degree + 1]))
                            .astype(np.int64) * np.array(LATTICE[:degree + 1]))
                    r = y[s][m] - X[m] @ cint
                    mse_total += float(np.mean(r * r))
                    coefs.append(cint.tolist())
                score = mse_total / 8.0
                if best is None or score < best[0]:
                    best = (score, clock, rho, coefs)
        score, clock, rho, coefs = best
        assert score ** 0.5 < 4.0
        banks.append({
            "bank": b, "mode": mode, "degree": degree, "clock": clock,
            "rho_quarters": rho, "coeffs": coefs, "mse": score,
        })
    return banks


def expanded_target(degree, roots, g):
    poly = np.array([g], dtype=object)
    for r in roots:
        new = np.zeros(len(poly) + 1, dtype=object)
        for i, a in enumerate(poly):
            new[i] += a * (-r)
            new[i + 1] += a * 16
        poly = new
    return np.array([int(v) for v in poly], dtype=np.int64)


def area_ticks(roots, g):
    poly = [Fraction(g)]
    for r in roots:
        new = [Fraction(0)] * (len(poly) + 1)
        for i, a in enumerate(poly):
            new[i] += a * (-r)
            new[i + 1] += a
        poly = new

    def antiderivative(v):
        return sum(a * Fraction(v) ** (i + 1) / (i + 1)
                   for i, a in enumerate(poly))

    total = Fraction(0)
    for a, b in zip(roots[:-1], roots[1:]):
        total += abs(antiderivative(b) - antiderivative(a))
    result = total * 12
    assert result.denominator == 1
    return int(result)


def recover_edges(banks):
    edges_by_bank = []
    for bank in banks:
        b = bank["bank"]
        mode, degree, rho = bank["mode"], bank["degree"], bank["rho_quarters"]
        C = np.array(bank["coeffs"], dtype=np.int64)
        if mode == "Q":
            root_ranges = [[1, 4], [12, 15]]
            gs = range(3, 10)
        else:
            root_ranges = [[1, 4], [5, 11], [12, 15]]
            gs = range(1, 4)
        candidates = []
        for i, j in itertools.combinations(range(8), 2):
            diff = C[i] - C[j]
            match = None
            for g in gs:
                for roots in itertools.product(
                        *[range(a, b + 1) for a, b in root_ranges]):
                    target = expanded_target(degree, roots, g)
                    if np.array_equal(diff, target) or \
                       np.array_equal(diff, -target):
                        assert match is None
                        match = (roots, g)
            if match is None:
                continue
            roots, g = match
            lo, hi = sorted([tuple(C[i].tolist()), tuple(C[j].tolist())])
            source = roots[0] - 1
            destination = roots[-1] - 12
            tag = g - 3 if mode == "Q" else roots[1] - 5
            area = area_ticks(roots, g)
            record = [b, mode, rho, list(lo), list(hi),
                      source, destination, tag, g, area]
            candidates.append({
                "pair": [i, j], "roots": list(roots), "g": g,
                "source": source, "destination": destination,
                "tag": tag, "area_ticks": area, "record": record,
            })
        assert len(candidates) == 4, (b, len(candidates))
        edges_by_bank.append(candidates)
    return edges_by_bank


# ---------------------------------------------------------------------------
# Route selection (meet in the middle over the 24 banks)
# ---------------------------------------------------------------------------

def solve_route(edges_by_bank, route_spec):
    total_edges = edges_by_bank
    start_node = route_spec["start"]
    finish_node = route_spec["finish"]
    checks = route_spec["checks"]
    area_check = next(c for c in checks if c["sum"] == "area_ticks")
    weighted_check = next(c for c in checks if c["sum"] != "area_ticks")
    M1, M2 = area_check["modulus"], weighted_check["modulus"]
    target1, target2 = area_check["value"], weighted_check["value"]
    match = re.search(
        r"\+(\d+)\*tag\+(\d+)\*g\+(\d+)\*source\+(\d+)\*destination",
        weighted_check["sum"])
    assert match is not None
    c_tag, c_g, c_source, c_dest = (int(v) for v in match.groups())

    def weighted(b, e):
        return (b + 1) * (e["area_ticks"] + c_tag * e["tag"] + c_g * e["g"]
                          + c_source * e["source"] + c_dest * e["destination"])

    def enumerate_prefix(b, cur, path, sum1, sum2, output):
        if b == 12:
            key = (cur, sum1, sum2)
            assert key not in output
            output[key] = tuple(path)
            return
        for ei, e in enumerate(total_edges[b]):
            if e["source"] != cur:
                continue
            path.append(ei)
            enumerate_prefix(b + 1, e["destination"], path,
                             (sum1 + e["area_ticks"]) % M1,
                             (sum2 + weighted(b, e)) % M2, output)
            path.pop()

    prefix = {}
    enumerate_prefix(0, start_node, [], 0, 0, prefix)
    assert prefix

    solutions = []

    def enumerate_suffix(start_node):
        def dfs(b, cur, path, sum1, sum2):
            if b == 24:
                if cur != finish_node:
                    return
                need1 = (target1 - sum1) % M1
                need2 = (target2 - sum2) % M2
                pre = prefix.get((start_node, need1, need2))
                if pre is not None:
                    solutions.append(pre + tuple(path))
                return
            for ei, e in enumerate(total_edges[b]):
                if e["source"] != cur:
                    continue
                path.append(ei)
                dfs(b + 1, e["destination"], path,
                    (sum1 + e["area_ticks"]) % M1,
                    (sum2 + weighted(b, e)) % M2)
                path.pop()
        dfs(12, start_node, [], 0, 0)

    for start_node in range(4):
        enumerate_suffix(start_node)
    assert len(solutions) == 1, len(solutions)
    return solutions[0]


# ---------------------------------------------------------------------------
# Cross-bank phase audit -> terminal material
# ---------------------------------------------------------------------------

def solve_audit(audit, banks, edges_by_bank):
    rows_by_right = collections.defaultdict(list)
    for row in audit["rows"]:
        rows_by_right[row["right_bank"]].append(row)

    sorted_coeffs = []
    for bank in banks:
        vectors = sorted(tuple(v) for v in bank["coeffs"])
        assert len(set(vectors)) == 8
        sorted_coeffs.append(vectors)

    def projection(vec, x, modulus):
        d = len(vec) - 1
        return sum(c * pow(x, k) * pow(16, d - k)
                   for k, c in enumerate(vec)) % modulus

    def operation(name, L, R, modulus):
        if name == "sum":
            return (L + R) % modulus
        if name == "difference":
            return (L - R) % modulus
        if name == "product":
            return (L * R) % modulus
        if name == "sum_twice":
            return (L + 2 * R) % modulus
        raise ValueError(name)

    def row_cost(row, left_choice, right_choice):
        L = projection(sorted_coeffs[row["left_bank"]][left_choice],
                       row["left_point"], row["modulus"])
        R = projection(sorted_coeffs[row["right_bank"]][right_choice],
                       row["right_point"], row["modulus"])
        value = operation(row["operation"], L, R, row["modulus"])
        return 0 if value == row["observed"] % row["modulus"] else row["weight"]

    # State: (choice for bank b-1, choice for bank b) -> (cost, path)
    dp = {}
    for c0 in range(8):
        dp[(None, c0)] = (0, (c0,))
    for b in range(1, 24):
        new = {}
        for (_, c_cur), (cost, path) in dp.items():
            for c_next in range(8):
                add = sum(row_cost(r, path[r["left_bank"]], c_next)
                          for r in rows_by_right[b])
                ncost = cost + add
                npath = path + (c_next,)
                key = (path[b - 1], c_next)
                old = new.get(key)
                if old is None or ncost < old[0] or \
                   (ncost == old[0] and npath < old[1]):
                    new[key] = (ncost, npath)
        dp = new
    best_cost, path = min(dp.values(), key=lambda item: (item[0], item[1]))
    assert best_cost == audit["minimum_weighted_disagreement"]

    terminal = []
    for b in range(24):
        vec = list(sorted_coeffs[b][path[b]])
        found = [c for c in edges_by_bank[b]
                 if vec in (c["record"][3], c["record"][4])]
        assert len(found) == 1
        c = found[0]
        lo, hi = c["record"][3], c["record"][4]
        partner = hi if vec == lo else lo
        terminal.append([
            b, banks[b]["mode"], banks[b]["rho_quarters"], vec, partner,
            c["source"], c["destination"], c["tag"], c["g"],
            c["area_ticks"],
        ])
    return path, best_cost, terminal


# ---------------------------------------------------------------------------
# Polarity ledger -> final envelope
# ---------------------------------------------------------------------------

def solve_polarity_ledger(ledger, edges_by_bank):
    entries = []
    for b in range(24):
        records = sorted(c["record"] for c in edges_by_bank[b])
        entries.extend(records[:3] if b <= 7 else records[:2])
    assert len(entries) == 56

    weights = []
    for record in entries:
        digest = hashlib.sha256(compact_json(record).encode("ascii")).digest()
        weights.append(int.from_bytes(digest[:24], "big"))
    target = int(ledger["checksum_decimal"])
    n = len(weights)

    from fpylll import BKZ, IntegerMatrix, LLL
    A = IntegerMatrix(n + 1, n + 1)
    for i in range(n):
        A[i, i] = 2
        A[i, n] = weights[i]
    for i in range(n):
        A[n, i] = 1
    A[n, n] = -target

    def find_solution():
        for row in range(n + 1):
            if int(A[row, n]) != 0:
                continue
            vals = [int(A[row, i]) for i in range(n)]
            for sign in (1, -1):
                vv = [sign * z for z in vals]
                if all(z in (1, 3) for z in vv):
                    bits = [(z - 1) // 2 for z in vv]
                    if sum(b * weights[i] for i, b in enumerate(bits)) == target:
                        return bits
        return None

    LLL.reduction(A, delta=0.999, eta=0.501)
    bits = find_solution()
    if bits is None:
        for block_size in (20, 30, 40, 50):
            BKZ.reduction(A, BKZ.Param(block_size=block_size, max_loops=8))
            bits = find_solution()
            if bits is not None:
                break
    assert bits is not None
    assert sum(b * weights[i] for i, b in enumerate(bits)) == target

    material = []
    for record, bit in zip(entries, bits):
        rec = copy.deepcopy(record)
        if bit == 1:
            rec[3], rec[4] = rec[4], rec[3]
        material.append(rec)
    return entries, bits, material


def main():
    register = read_mrcy_register(WAV_PATH)["register"]
    print(f"[*] WAV: {WAV_PATH}")
    with wave.open(str(WAV_PATH), "rb") as w:
        assert w.getframerate() == register["sample_rate"]
        assert w.getnchannels() == 2 and w.getsampwidth() == 2
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
        stereo = pcm.reshape(-1, 2).astype(np.float64)
    print(f"[*] frames={len(stereo)}")

    print("[*] Layer 1: decoding chirp pages and RS repair...")
    archive, archive_bytes = decode_layer1(stereo, register)
    (OUT_DIR / "layer1_archive.json").write_bytes(archive_bytes)
    print(f"    archive bytes={len(archive_bytes)} station={archive['station']!r}")

    print("[*] Layer 2: parsing 240 passes and deconvolving 24 banks...")
    tail = stereo[register["capture_offset_frames"]:].astype(np.int64)
    sync = np.array(archive["acquisition"]["sync_iq"], dtype=np.int64)
    passes = parse_passes(tail, sync)
    channels, observations, live_masks = recover_channel_and_observation(
        passes, archive)
    source_signals = deconvolve_all(channels, observations, live_masks)
    print("    exact integer recovery verified for all 24 banks")

    print("[*] Fitting sweep polynomials...")
    banks = fit_sweep_banks(source_signals)
    for bank in banks:
        print(f"    bank {bank['bank']:2d} {bank['mode']} clock={bank['clock']:+d} "
              f"rho={bank['rho_quarters']} RMS={bank['mse'] ** 0.5:.3f} Hz")
    edges_by_bank = recover_edges(banks)
    print("    4 authenticated intersection edges per bank recovered")
    (OUT_DIR / "sweep_banks_and_edges.json").write_text(
        json.dumps({"banks": banks, "edges_by_bank": edges_by_bank}, indent=1))

    print("[*] Solving anonymous route...")
    route = solve_route(edges_by_bank, archive["route"])
    print(f"    route edge indices={route}")
    route_material = [edges_by_bank[b][ei]["record"]
                      for b, ei in enumerate(route)]
    route_json = compact_json(route_material)
    route_key = hashlib.sha256(route_json.encode("ascii")).digest()
    audit_plain = hmac_decrypt(
        route_key, bytes.fromhex(archive["sealed_audit"]["ciphertext_hex"]))
    assert hashlib.sha256(audit_plain).hexdigest() == \
        archive["sealed_audit"]["plaintext_sha256"]
    phase_audit = json.loads(audit_plain)
    print(f"    route envelope opened, audit rows={len(phase_audit['rows'])}")

    print("[*] Solving cross-bank phase audit...")
    audit_choices, audit_cost, terminal_material = solve_audit(
        phase_audit, banks, edges_by_bank)
    print(f"    choices={audit_choices} cost={audit_cost}")
    terminal_json = compact_json(terminal_material)
    (OUT_DIR / "terminal_material.json").write_text(terminal_json)
    terminal_key = hashlib.sha256(terminal_json.encode("ascii")).digest()
    polarity_plain = hmac_decrypt(
        terminal_key,
        bytes.fromhex(phase_audit["sealed_polarity_ledger"]["ciphertext_hex"]))
    assert hashlib.sha256(polarity_plain).hexdigest() == \
        phase_audit["sealed_polarity_ledger"]["plaintext_sha256"]
    polarity = json.loads(polarity_plain)
    (OUT_DIR / "polarity_ledger.json").write_bytes(polarity_plain)
    print(f"    polarity ledger opened ({len(polarity_plain)} bytes)")

    print("[*] Solving 56-bit polarity subset sum with LLL...")
    entries, bits, final_material = solve_polarity_ledger(
        polarity, edges_by_bank)
    print(f"    bits={''.join(map(str, bits))} ones={sum(bits)}")
    final_json = compact_json(final_material)
    (OUT_DIR / "final_material.json").write_text(final_json)
    final_key = hashlib.sha256(final_json.encode("ascii")).digest()
    final_envelope = polarity["final_envelope"]
    plaintext = hmac_decrypt(
        final_key, bytes.fromhex(final_envelope["ciphertext_hex"]))
    assert hashlib.sha256(plaintext).hexdigest() == \
        final_envelope["plaintext_sha256"]
    (OUT_DIR / "final_plaintext.bin").write_bytes(plaintext)
    flag = plaintext.decode("utf-8")
    (OUT_DIR / "flag.txt").write_text(flag + "\n")
    print(f"[+] Final plaintext SHA-256 matches: "
          f"{hashlib.sha256(plaintext).hexdigest()}")
    print(f"[+] FLAG: {flag}")


if __name__ == "__main__":
    main()
