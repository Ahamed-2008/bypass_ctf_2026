#!/usr/bin/env python3
"""Feral Circuit: recover the flag from the logic capture.

Usage: python3 "Feral Circuit.py" Feral_Circuit3.vcd
Needs numpy, plus gcc on PATH for the two brute-force searches written in C.
"""

import base64
import hashlib
import itertools
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
import zlib
from collections import Counter, defaultdict
from fractions import Fraction
from functools import lru_cache

import numpy as np

# Record 1: branch and bound over instrument placements.
PLACEMENT_C = r"""
#include <stdio.h>
int P[11][11],I[11][11],D[11][11],a[11],b[11],best=1<<30,cnt;
void go(int i,int u,int c){ if(c>best)return; if(i==11){ if(c<best){best=c;cnt=0;for(int k=0;k<11;k++)b[k]=a[k];} cnt++; return;}
 for(int s=0;s<11;s++) if(!(u>>s&1)&&P[i][s]>=0){int d=c+P[i][s];for(int k=0;k<i;k++)d+=I[i][k]*D[s][a[k]];a[i]=s;go(i+1,u|1<<s,d);}}
int main(){int*p[3]={&P[0][0],&I[0][0],&D[0][0]};for(int t=0;t<3;t++)for(int i=0;i<121;i++)scanf("%d",p[t]+i);go(0,0,0);fprintf(stderr,"cnt %d\n",cnt);for(int k=0;k<11;k++)printf("%s%d",k?",":"",b[k]);printf("|%d",best);}
"""

# Record 37: search divisor, start position and start velocity.
PENDULUM_C = r"""
#include <stdio.h>
int I[999],T[99],S[99];int main(){int n,m,fp;scanf("%d%d%d",&n,&m,&fp);for(int i=0;i<n;i++)scanf("%d",I+i);for(int i=0;i<m;i++)scanf("%d%d",T+i,S+i);
int G[]={2,3,5};static int X[999];
for(int d=12;d<=48;d++)for(int x0=-150;x0<=150;x0++)for(int v0=-50;v0<=50;v0++){int x=x0,v=v0;for(int t=0;t<n;t++){int q=x>=0?x/d:-((-x+d-1)/d);v+=I[t]-q;x+=v;X[t]=x;}
 if(x!=fp||v>460||v<-460)continue;
 for(int k=-3;k<=3;k++)for(int g=0;g<3;g++)for(int a=0;a<m;a++){int t=T[a]+k;if(t<0||t>=n)continue;int b=S[a]-G[g]*X[t];if(b>600||b<-600)continue;int c=0;for(int j=0;j<m;j++){int u=T[j]+k;c+=u>=0&&u<n&&G[g]*X[u]+b==S[j];}
 if(c>=m-6){printf("%d,%d,%d,%d,%d,%d,%d|",x0,v0,d,v,k,G[g],b);int f=1;/*sorted later*/for(int j=0;j<m;j++){int u=T[j]+k;if(!(u>=0&&u<n&&G[g]*X[u]+b==S[j])){printf(f?"%d":",%d",T[j]);f=0;}}puts("");}}}}
"""

RECORDS = []  # encrypted records from the ARCHIVE bus
OPENED = {}  # record number -> decrypted puzzle files
ANSWERS = {}  # record number -> answer text that keys the next record


# --- capture and record chain ---


def read_capture(path):
    """Sample every bus on the rising clock edge."""
    now, samples = {}, []
    with open(path) as capture:
        for line in capture:
            line = line.strip()
            if line == "1A":
                samples.append(tuple(now[k] for k in "BCDE"))
            elif line[:1] == "b" and " " in line:
                value, signal = line[1:].split()
                now[signal] = int(value, 2)
    return samples


def recover_dispatch(samples):
    """Learn the BUS bit order and polarity, then decode the MODE 1 bytes."""
    probes = [(ref, bus) for mode, ref, bus, _ in samples if mode == 0]
    lanes = fit_lanes(probes, 8, 8)
    text = bytes(undo_lanes(s[2], lanes) for s in samples if s[0] == 1)
    return text, zlib.crc32(text)


def split_archive(samples, size):
    """Join the 256-bit words and cut them into length-prefixed records."""
    raw = b"".join(s[3].to_bytes(32, "big") for s in samples if s[0] == 2)[:size]
    records, pos = [], 0
    while pos < len(raw):
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        records.append(raw[pos + 4 : pos + 4 + length])
        pos += 4 + length
    return records


def decrypt(number, previous):
    """XOR a record with its SHAKE256 stream and inflate it."""
    data = RECORDS[number - 1]
    seed = b"FC" + struct.pack(">I", number) + previous
    stream = hashlib.shake_256(seed).digest(len(data))
    return zlib.decompress(bytes(a ^ b for a, b in zip(data, stream)))


def parse_record(plain):
    """Split a record into puzzle titles and puzzle files."""
    if plain[:4] != b"FWR3":
        raise ValueError("bad record magic")
    titles, files, pos = [], [], 4
    while pos < len(plain):
        tag = plain[pos : pos + 4]
        length = struct.unpack(">I", plain[pos + 4 : pos + 8])[0]
        chunk = plain[pos + 8 : pos + 8 + length]
        pos += 8 + length
        if tag == b"SPEC":
            titles.append(chunk.decode().split("\n")[0])
        else:
            files.append({f["name"]: f.get("json", f) for f in json.loads(chunk)})
    return titles, files


# --- helpers shared by the record solvers ---


def load_files(number):
    return [dict(files) for files in OPENED[number]]


def only_file(files):
    return next(iter(files.values()))


def join_values(values, sep=","):
    return sep.join(map(str, values))


def check_sha(answer, data):
    return hashlib.sha256(answer.encode()).hexdigest() == data["answer_sha256"]


def store(number, *answers):
    ANSWERS[number] = "\n".join(answers)


def pick_by_next_record(number, candidates):
    """Where the wording is ambiguous, keep the answer that decrypts next."""
    for answers in candidates:
        try:
            parse_record(decrypt(number + 1, "\n".join(answers).encode()))
        except (zlib.error, ValueError):
            continue
        return store(number, *answers)
    raise RuntimeError(f"record {number}: no candidate opens the next record")


def run_c(source, stdin):
    with tempfile.TemporaryDirectory() as folder:
        code, binary = os.path.join(folder, "s.c"), os.path.join(folder, "s")
        with open(code, "w") as handle:
            handle.write(source)
        subprocess.run(["gcc", "-O3", "-w", code, "-o", binary], check=True)
        return subprocess.run(
            [binary], input=stdin, capture_output=True, text=True, check=True
        ).stdout


def fit_lanes(probes, width=8, lines=8):
    """For each logical bit pick the physical line and polarity that fit best."""
    return [
        min(
            (sum(((l >> i) & 1) != (((p >> k) & 1) ^ x) for l, p in probes), k, x)
            for k in range(lines)
            for x in (0, 1)
        )
        for i in range(width)
    ]


def undo_lanes(value, lanes):
    return sum((((value >> k) & 1) ^ x) << i for i, (_, k, x) in enumerate(lanes))


def solve_mod(rows, p):
    """Gauss-Jordan over GF(p); None if the system is singular."""
    n = len(rows[0]) - 1
    rows = [r[:] for r in rows]
    for c in range(n):
        k = next((i for i in range(c, len(rows)) if rows[i][c] % p), None)
        if k is None:
            return None
        rows[c], rows[k] = rows[k], rows[c]
        inverse = pow(rows[c][c], -1, p)
        rows[c] = [x * inverse % p for x in rows[c]]
        for i in range(len(rows)):
            if i != c and rows[i][c]:
                f = rows[i][c]
                rows[i] = [(x - f * y) % p for x, y in zip(rows[i], rows[c])]
    return [rows[i][-1] % p for i in range(n)]


def poly_eval(coefficients, x, p):
    result = 0
    for a in reversed(coefficients):
        result = (result * x + a) % p
    return result


# GF(2^8) with the 0x11b polynomial, generator 3
GF_EXP = [1] * 512
for _i in range(1, 512):
    _v = GF_EXP[_i - 1]
    _v ^= _v << 1
    GF_EXP[_i] = _v ^ 0x11B if _v > 255 else _v
GF_LOG = {GF_EXP[i]: i for i in range(255)}


def mul_gf256(a, b):
    return GF_EXP[GF_LOG[a] + GF_LOG[b]] if a and b else 0


def solve_gf256(rows):
    n = len(rows[0]) - 1
    rows = [r[:] for r in rows]
    for c in range(n):
        k = next((i for i in range(c, len(rows)) if rows[i][c]), None)
        if k is None:
            return None
        rows[c], rows[k] = rows[k], rows[c]
        inverse = GF_EXP[255 - GF_LOG[rows[c][c]]]
        rows[c] = [mul_gf256(x, inverse) for x in rows[c]]
        for i in range(len(rows)):
            if i != c and rows[i][c]:
                f = rows[i][c]
                rows[i] = [x ^ mul_gf256(f, y) for x, y in zip(rows[i], rows[c])]
    return [rows[i][-1] for i in range(n)]


def dot_gf256(a, b):
    result = 0
    for x, y in zip(a, b):
        result ^= mul_gf256(x, y)
    return result


# --- one solver per record, in chain order ---


def record_01():
    """Record 1: Coupled Placement and Frozen Recurrence."""
    data1, data2 = map(only_file, load_files(1))
    q = data1
    s = "".join(
        (
            " ".join((str(-1 if v is None else v) for v in row)) + "\n"
            for M in (q["placement"], q["interaction"], q["distance"])
            for row in M
        )
    )
    answer1 = run_c(PLACEMENT_C, s)
    R = data2
    p = R["modulus"]
    T = R["traces"]

    def solve(M):
        n = 11
        M = [r[:] for r in M]
        for c in range(n):
            k = next((i for i in range(c, n) if M[i][c] % p), None)
            if k is None:
                return None
            M[c], M[k] = (M[k], M[c])
            iv = pow(M[c][c], -1, p)
            M[c] = [x * iv % p for x in M[c]]
            for i in range(n):
                if i != c and M[i][c]:
                    f = M[i][c]
                    M[i] = [(x - f * y) % p for x, y in zip(M[i], M[c])]
        return [r[-1] for r in M]

    def ev(c, s, m):
        s = s[:]
        for _ in range(m):
            s.append(sum((x * y for x, y in zip(c, s[::-1][:11]))) % p)
        return s[11:]

    while 1:
        S = random.sample(T, 11)
        c = solve([t[:11][::-1] + [t[11]] for t in S])
        if c and sum(
            (sum((x != y for x, y in zip(ev(c, t[:11], 7), t[11:]))) == 1 for t in T)
        ) == len(T):
            break
    answer2 = (
        ",".join(map(str, c)) + "|" + ",".join(map(str, ev(c, R["terminal_seed"], 32)))
    )
    store(1, answer1, answer2)


def record_02():
    """Record 2: Packed Oracle and Halfword Machine."""
    data1, data2 = load_files(2)
    fx = data1["assembler-fixtures.json"]["fixtures"]
    CT = data1["compound-traces.json"]["traces"]
    order = []
    mask = []
    for o in range(3):
        b = max(
            (
                Counter(
                    (bytes.fromhex(f["packed"])[o] ^ f["logical"][s] for f in fx)
                ).most_common(1)[0][::-1]
                + (s,)
                for s in range(3)
            )
        )
        order.append(b[2])
        mask.append(b[1])

    def unp(b):
        out = []
        for i in range(0, len(b), 3):
            t = [0] * 3
            for o in range(3):
                t[order[o]] = b[i + o] ^ mask[o]
            out.append(t)
        return out

    N = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]

    def fwd(r, P, op):
        r = r[:]
        for o, a, b in P:
            k = op[o]
            if k == "XOR":
                r[a] ^= b
            elif k == "ADD":
                r[a] = r[a] + b & 255
            elif k == "ROL":
                s = b % 8
                r[a] = (r[a] << s | r[a] >> 8 - s) & 255
            elif k == "SWAP":
                r[a], r[b] = (r[b], r[a])
            elif k == "MIX":
                r[a] = r[a] + r[b] & 255
            elif k == "MUL":
                r[a] = r[a] * (b | 1) & 255
            else:
                r[a] ^= r[b]
        return r

    def bwd(r, P, op):
        r = r[:]
        for o, a, b in reversed(P):
            k = op[o]
            if k == "XOR":
                r[a] ^= b
            elif k == "ADD":
                r[a] = r[a] - b & 255
            elif k == "ROL":
                s = -b % 8
                r[a] = (r[a] << s | r[a] >> 8 - s) & 255
            elif k == "SWAP":
                r[a], r[b] = (r[b], r[a])
            elif k == "MIX":
                r[a] = r[a] - r[b] & 255
            elif k == "MUL":
                r[a] = r[a] * pow(b | 1, -1, 256) & 255
            else:
                r[a] ^= r[b]
        return r

    T = [
        (
            list(bytes.fromhex(t["before"])),
            unp(bytes.fromhex(t["packed_stream"])),
            list(bytes.fromhex(t["exported_after"])),
        )
        for t in CT
    ]
    prog = unp(base64.b64decode(data1["program.bin"]["base64"]))
    ops = sorted({p[0] for p in prog})
    sol = []
    for pm in itertools.permutations(N):
        op = dict(zip(ops, pm))
        c = [set(range(16)) for _ in range(16)]
        ok = 1
        for b, P, e in T:
            try:
                a = fwd(b, P, op)
            except IndexError:
                ok = 0
                break
            if sorted(a) != sorted(e):
                ok = 0
                break
            for i in range(16):
                c[i] = {j for j in c[i] if a[j] == e[i]}
            if not all(c):
                ok = 0
                break
        if ok:
            sol.append((op, c))
    op, c = sol[0]
    bus = [min(x) for x in c]
    ex = bytes.fromhex(data1["terminal.json"]["exported"])
    t = [0] * 16
    for i in range(16):
        t[bus[i]] = ex[i]
    ini = bwd(t, prog, op)
    assert fwd(ini, prog, op) == t
    J = lambda x: ",".join(map(str, x))
    answer1 = "|".join(
        [bytes(ini).hex(), J(order), J(mask), J(bus), J((f"{o}:{op[o]}" for o in ops))]
    )
    H = only_file(data2)
    M = 65535

    def st(r, P, op, rev=0):
        r = r[:]
        for o, a, b in reversed(P) if rev else P:
            k = op[o]
            if k == 0:
                r[a] ^= b
            elif k == 1:
                r[a] = r[a] + (-b if rev else b) & M
            elif k == 2:
                s = (-b if rev else b) % 16
                r[a] = (r[a] << s | r[a] >> 16 - s) & M
            elif k == 3:
                r[a], r[b] = (r[b], r[a])
            elif k == 4:
                r[a] = r[a] + (-r[b] if rev else r[b]) & M
            elif k == 5:
                r[a] = r[a] * (pow(2 * b + 1, -1, 65536) if rev else 2 * b + 1) & M
            else:
                r[a] ^= r[b] & 65520
        return r

    ops = sorted({p[0] for p in H["program"]})
    for pm in itertools.permutations(range(7)):
        op = dict(zip(ops, pm))
        try:
            if all((st(x, P, op) == y for x, P, y in H["probes"])):
                i = st(H["terminal"], H["program"], op, 1)
                answer2 = J(i)
        except IndexError:
            pass
    store(2, answer1, answer2)


def record_03():
    """Record 3: Predicate Machine and Quadrature Watermark."""
    data1, data2 = map(only_file, load_files(3))

    def f(r, P, mp, rev=0):
        r = r[:]
        for o, a, b, c in reversed(P) if rev else P:
            m = mp[o]
            if r[b] % m < r[c] % m:
                r[a] = r[a] + (-r[b] if rev else r[b]) & 255
            else:
                r[a] ^= r[c]
        return r

    ops = sorted({p[0] for p in data1["program"]})
    for pm in itertools.permutations([3, 5, 7, 11]):
        mp = dict(zip(ops, pm))
        if all((f(x, P, mp) == y for x, P, y in data1["probes"])):
            answer1 = bytes(f(data1["terminal"], data1["program"], mp, 1)).hex()
            check_sha(answer1, data1)

    def sy(x):
        x = np.array(x, float).reshape(-1, 64)
        F = abs(np.fft.fft(x, axis=1))[:, data2["bins"]]
        out = []
        for r in F:
            s = np.sort(r)[::-1]
            o = np.argsort(r)[::-1]
            out.append((o[0],) if s[1] < 0.5 * s[0] else tuple(sorted(o[:2])))
        return (out, F)

    p, F = sy(data2["pilot"])
    m = dict(zip(p, data2["alphabet"]))
    answer2 = "".join((m.get(t, "?") for t in sy(data2["target"])[0]))
    check_sha(answer2, data2)
    store(3, answer1, answer2)


def record_04():
    """Record 4: Interference Spectrum and Factory Interlock."""
    data1, data2 = map(only_file, load_files(4))
    n = 21
    adj = defaultdict(set)
    for a, b in data1["edges"]:
        adj[a].add(b)
        adj[b].add(a)
    C = data1["costs"]
    lb = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        lb[i] = lb[i + 1] + min(C[i])
    best = [10**9, None]
    c = [None] * n

    def go(i, s):
        if s + lb[i] >= best[0]:
            return
        if i == n:
            best[0] = s
            best[1] = c[:]
            return
        for k in range(4):
            if all((c[j] != k for j in adj[i] if j < i)):
                c[i] = k
                go(i + 1, s + C[i][k])
                c[i] = None

    go(0, 0)
    answer1 = f"{best[0]}|{join_values(best[1], '')}"
    Jb = data2["jobs"]

    @lru_cache(None)
    def m(p, j, q):
        if all((x == 3 for x in p)):
            return max(j)
        r = 10**9
        for k in range(5):
            if p[k] < 3:
                r = min(r, m(*nx(p, j, q, k)))
        return r

    def nx(p, j, q, k):
        a, d = Jb[k][p[k]]
        e = max(j[k], q[a]) + d
        return (
            p[:k] + (p[k] + 1,) + p[k + 1 :],
            j[:k] + (e,) + j[k + 1 :],
            q[:a] + (e,) + q[a + 1 :],
        )

    s = ((0,) * 5, (0,) * 5, (0,) * 3)
    v = m(*s)
    o = []
    while len(o) < 15:
        for k in range(5):
            if s[0][k] < 3 and m(*nx(*s, k)) == v:
                s = nx(*s, k)
                o.append(k)
                break
    answer2 = f"{v}|{join_values(o)}"
    store(4, answer1, answer2)


def record_05():
    """Record 5: Fragmented Seating and Eight-Lane Stegogram."""
    data1, data2 = map(only_file, load_files(5))
    N = data1["names"]
    sol = []

    def ok(p):
        for c in data1["constraints"]:
            if c["a"] in p and c["b"] in p:
                a, b = (p[c["a"]], p[c["b"]])
                d = abs(a - b)
                v = c["value"]
                if not {
                    "distance": d == v,
                    "before": a < b,
                    "parity": d % 2 == v,
                    "gap": d >= v,
                }[c["kind"]]:
                    return 0
        return 1

    def go(i, p):
        if i == 10:
            sol.append(sorted(p, key=p.get))
            return
        for s in range(10):
            if s not in p.values():
                p[N[i]] = s
                if ok(p):
                    go(i + 1, p)
                del p[N[i]]

    go(0, {})
    answer1 = join_values(sol[0])
    m = fit_lanes(data2["probes"])
    nib = []
    for v in data2["channel"]:
        v = undo_lanes(v, m)
        b = [0] + [v >> i & 1 for i in range(7)]
        s = 0
        for i in range(1, 8):
            if b[i]:
                s ^= i
        if s:
            b[s] ^= 1
        nib.append(b[3] << 3 | b[5] << 2 | b[6] << 1 | b[7])
    for k in (0, 1):
        answer2 = bytes(
            (nib[i + k] << 4 | nib[i + 1 - k] for i in range(0, 96, 2))
        ).decode("latin1")
        if check_sha(answer2, data2):
            store(5, answer1, answer2)


def record_06():
    """Record 6: Postfix Scriptorium and Rational Refraction."""
    data1, data2 = map(only_file, load_files(6))

    def rol(a, b):
        b %= 8
        return (a << b | a >> 8 - b) & 255

    O = {
        "ADD": lambda a, b: a + b & 255,
        "SUB": lambda a, b: a - b & 255,
        "MUL": lambda a, b: a * b & 255,
        "XOR": lambda a, b: a ^ b,
        "ROL": rol,
        "MIX": lambda a, b: 3 * a + 5 * b & 255,
    }

    def ev(e, m):
        s = []
        for t in e:
            if isinstance(t, str):
                b = s.pop()
                a = s.pop()
                s.append(O[m[t]](a, b))
            else:
                s.append(t)
        return s[0]

    best = []
    for pm in itertools.permutations(O):
        m = dict(zip(data1["operators"], pm))
        best.append(
            (
                sum(
                    (
                        ev(c["expression"], m) != c["result"]
                        for c in data1["calibration"]
                    )
                ),
                pm,
            )
        )
    best.sort()
    m = dict(zip(data1["operators"], best[0][1]))
    g = bytes((ev(e, m) for e in data1["program"]))
    answer1 = g.decode() + "|" + join_values((f"{k}:{m[k]}" for k in sorted(m)))
    p = data2["prime"]
    n = data2["numerator_degree"] + 1
    d = data2["denominator_degree"]
    R = data2["rows"]
    while 1:
        S = random.sample(R, n + d)
        c = solve_mod(
            [
                [pow(x, i, p) for i in range(n)]
                + [-y * pow(x, i, p) % p for i in range(d)]
                + [y * pow(x, d, p) % p]
                for x, y in S
            ],
            p,
        )
        if not c:
            continue
        N = c[:n]
        D = c[n:] + [1]
        bad = [x for x, y in R if poly_eval(N, x, p) != y * poly_eval(D, x, p) % p]
        if len(bad) <= 12:
            break
    answer2 = "|".join(map(join_values, (N, D, sorted(bad))))
    store(6, answer1, answer2)


def record_07():
    """Record 7: Split Codeword and Projective Alphabet."""
    data1, data2 = map(only_file, load_files(7))
    p = 257
    R = data1["observations"]
    while 1:
        S = random.sample(R, 9)
        c = solve_mod(
            [[pow(x, i, p) for i in range(9)] + [(y - pow(x, 9, p)) % p] for x, y in S],
            p,
        )
        if c and sum((poly_eval(c + [1], x, p) != y for x, y in R)) <= 5:
            break
    answer1 = join_values((x for x in range(p) if poly_eval(c + [1], x, p) == 0))
    check_sha(answer1, data1)

    def mob(m, x):
        a, b, c, d = m
        n, e = (a, c) if x == 257 else ((a * x + b) % p, (c * x + d) % p)
        return 257 if e == 0 else n * pow(e, -1, p) % p

    P = data2["probes"]

    def fit(S):
        rows = []
        for x, y in S:
            X = (1, 0) if x == 257 else (x, 1)
            Y = (1, 0) if y == 257 else (y, 1)
            rows.append([X[0] * Y[1], X[1] * Y[1], -X[0] * Y[0], -X[1] * Y[0]])
        s = solve_mod([[v % p for v in r[:3]] + [-r[3] % p] for r in rows], p)
        if s:
            return s + [1]
        s = solve_mod(
            [[r[0] % p, r[1] % p, r[2] % p * 0 + r[3] % p, -r[2] % p] for r in rows], p
        )
        return s[:2] + [1, s[2]] if s else None

    while 1:
        m = fit(random.sample(P, 3))
        if (
            m
            and (m[0] * m[3] - m[1] * m[2]) % p
            and (sum((mob(m, x) != y for x, y in P)) <= 9)
        ):
            break
    inv = [m[3], -m[1] % p, -m[2] % p, m[0]]
    for q in (m, inv):
        answer2 = "".join((chr(mob(q, x)) for x in data2["target"]))
        if check_sha(answer2, data2):
            store(7, answer1, answer2)


def record_08():
    """Record 8: Fractional Press and Threefold Budget."""
    data1, data2 = map(only_file, load_files(8))
    x = Fraction(int(data1["tag_hex"], 16), 2 ** data1["denominator_power"])
    W = data1["weights"]
    S = sum(W)
    s = ""
    for _ in range(data1["length"]):
        t = x * S
        c = 0
        for ch, w in zip(data1["alphabet"], W):
            if c <= t < c + w:
                s += ch
                x = (t - c) / w
                break
            c += w
    I = sorted(data2["items"], key=lambda i: i["id"])
    n = len(I)
    suf = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        suf[i] = suf[i + 1] + I[i]["value"]

    def frac(i, b):
        r = 10**9
        for k in range(3):
            c = b[k]
            v = 0
            for co, va in srt[i][k]:
                if co <= c:
                    c -= co
                    v += va
                else:
                    v += va * c / co
                    break
            r = min(r, v)
        return r

    srt = [
        [
            sorted(
                ((it["costs"][k], it["value"]) for it in I[i:]),
                key=lambda t: -t[1] / (t[0] + 1e-09),
            )
            for k in range(3)
        ]
        for i in range(n + 1)
    ]
    best = [-1, None]

    def go(i, b, v, ch):
        if v > best[0]:
            best[:] = [v, ch]
        if i == n or v + frac(i, b) <= best[0]:
            return
        c = I[i]["costs"]
        if all((p >= q for p, q in zip(b, c))):
            go(
                i + 1,
                [p - q for p, q in zip(b, c)],
                v + I[i]["value"],
                ch + [I[i]["id"]],
            )
        go(i + 1, b, v, ch)

    go(0, data2["budgets"], 0, [])
    answer2 = f"{best[0]}|{join_values(best[1])}"
    store(8, s, answer2)


def record_09():
    """Record 9: Mosaic of Salt: Damaged Tesserae and Last Logbook: Anonymous Media."""
    data1, data2 = load_files(9)
    C = data1["mural-card.json"]
    T = {}
    for k, v in data1.items():
        if k.startswith("tiles/"):
            raw = base64.b64decode(v["base64"])
            im = (
                np.frombuffer(raw[-24 * 24 * 3 :], np.uint8)
                .reshape(24, 24, 3)
                .astype(int)
            )
            T[k[6:-4]] = [
                im[0, 1:23],
                im[1:23, 23],
                im[23, 1:23][::-1],
                im[1:23, 0][::-1],
            ]
    ids = sorted(T)
    n = len(ids)
    E = np.array([T[i] for i in ids])
    dark = E.reshape(n, 4, -1).max(2) <= 6
    M = (
        abs(
            E[:, :, None, None, :, :]
            - E[None, None, :, :, ::-1, :].transpose(0, 1, 2, 3, 4, 5)
        ).sum((4, 5))
        <= C["threshold"]
    )
    for i in range(n):
        M[i, :, i, :] = 0
    M &= ~dark[:, :, None, None]
    M &= ~dark[None, None]
    S = 7
    sol = []
    g = []

    def go(p, used):
        if p == 49:
            sol.append(g[:])
            return
        r, c = divmod(p, S)
        for t in range(n):
            if used >> t & 1 or (p == 0 and ids[t] != C["anchor"]):
                continue
            for k in range(4):
                e = lambda i: (i - k) % 4
                if (
                    dark[t, e(0)] != (r == 0)
                    or dark[t, e(3)] != (c == 0)
                    or dark[t, e(1)] != (c == 6)
                    or (dark[t, e(2)] != (r == 6))
                ):
                    continue
                if c:
                    t2, k2 = g[-1]
                    if not M[t2, (1 - k2) % 4, t, e(3)]:
                        continue
                if r:
                    t2, k2 = g[-7]
                    if not M[t2, (2 - k2) % 4, t, e(0)]:
                        continue
                g.append((t, k))
                go(p + 1, used | 1 << t)
                g.pop()

    go(0, 0)
    answer1 = join_values((f"{ids[t]}:{k}" for t, k in sol[0]))
    H = data2["headers.json"]
    off = {}
    for m in ("amber", "obsidian"):
        off[m] = Counter(
            (
                c["raw"] - c["trusted"]
                for c in H["clock_calibration"]
                if c["medium"] == m
            )
        ).most_common(2)
    fr = {
        m: [
            (f["raw_time"] - off[m][0][0], f["fragment"])
            for f in data2[m + ".json"]["fragments"]
        ]
        for m in off
    }
    val = []
    for h in H["headers"]:
        a = [f for t, f in fr["amber"] if abs(t - h["time"]) <= 2]
        o = [f for t, f in fr["obsidian"] if abs(t - h["time"]) <= 2]
        for x in set(a):
            for y in set(o):
                if (
                    hashlib.sha256(
                        f"{h['id']}|{h['sequence']}|{h['time']}|{x + y}|{h['parent']}".encode()
                    ).hexdigest()
                    == h["digest"]
                ):
                    val.append((h, x + y))
    by = {h["digest"]: (h, p) for h, p in val}
    d = H["terminal"]
    ch = []
    while d != H["genesis"]:
        h, p = by[d]
        ch.append((h, p))
        d = h["parent"]
    ch.reverse()
    answer2 = (
        join_values((h["id"] for h, _ in ch))
        + "|"
        + hashlib.sha256("".join((p for _, p in ch)).encode()).hexdigest()
    )
    store(9, answer1, answer2)


def record_10():
    """Record 10: Textile Codec and Physical Instruction Bus."""
    data1, data2 = load_files(10)
    data2 = only_file(data2)
    card = data1["archive-card.json"]
    W = data1["codec-calibration.json"]
    tab = [None] * 95
    for w in W["witnesses"]:
        tab[w["index"]] = Counter(w["observations"]).most_common(1)[0][0]
    assert sorted(tab) == sorted(W["possible_characters"])
    good = {}
    fs = [k for k in data1 if k.startswith("weaves")]
    for k in fs:
        d = base64.b64decode(data1[k]["base64"])
        crc = int.from_bytes(d[:4], "big")
        sz = int.from_bytes(d[4:6], "big")
        pv = d[6]
        r = d[7:]
        if len(r) % 2:
            continue
        t = tab[:]
        o = []
        try:
            for i in range(0, len(r), 2):
                if r[i] == 0:
                    raise ValueError
                for _ in range(r[i]):
                    c = t.pop(r[i + 1])
                    t.insert(0, c)
                    o.append(c)
        except (ValueError, IndexError):
            continue
        if len(o) != sz:
            continue
        n = len(o)
        L = sorted(range(n), key=lambda i: o[i])
        for p in range(n):
            q = p
            s = []
            for _ in range(n):
                q = L[q]
                s.append(o[q])
            s = bytes(s)
            if zlib.crc32(s) == crc:
                good[s, pv] = crc
                break
    by = defaultdict(list)
    for (s, pv), c in good.items():
        by[s[:2]].append((s, pv, c))
    sols = []

    def go(i, ch):
        if i == 16:
            if ch[-1][2] == card["terminal_crc32"]:
                sols.append(ch)
            return
        for x in by[b"%02d" % i]:
            if not ch or x[1] == ch[-1][2] & 255:
                go(i + 1, ch + [x])

    go(0, [])
    for ch in sols:
        m = b"".join((x[0][3:] for x in ch))
        f = b"".join((x[0] for x in ch))
        if card["archive_sha256"] in (
            hashlib.sha256(m).hexdigest(),
            hashlib.sha256(f).hexdigest(),
        ):
            answer1 = m.decode()
    R = data2["assembly"]
    src = []
    mask = []
    for o in range(4):
        b = max(
            (
                (
                    Counter((p[o] ^ l[s] for l, p in R)).most_common(1)[0][1],
                    Counter((p[o] ^ l[s] for l, p in R)).most_common(1)[0][0],
                    s,
                )
                for s in range(4)
            )
        )
        src.append(b[2])
        mask.append(b[1])

    def un(p):
        t = [0] * 4
        for o in range(4):
            t[src[o]] = p[o] ^ mask[o]
        return t

    def rot(v, s):
        s %= 8
        return (v << s | v >> 8 - s) & 255

    def st(r, P, op, rev=0):
        r = r[:]
        for o, a, b, c in reversed(P) if rev else P:
            k = op[o]
            if k == 0:
                r[a] ^= r[b] ^ r[c]
            elif k == 1:
                r[a] = r[a] + (r[b] - r[c]) * (-1 if rev else 1) & 255
            elif k == 2:
                r[a] = rot(r[a], (-1 if rev else 1) * (r[b] & 7))
            else:
                r[a], r[b] = (r[b], r[a])
        return r

    T = [(x, [un(p) for p in P], y) for x, P, y in data2["traces"]]
    P = [un(p) for p in data2["program"]]
    ops = sorted({p[0] for p in P})
    for pm in itertools.permutations(range(4)):
        op = dict(zip(ops, pm))
        if all((st(x, p, op) == y for x, p, y in T)):
            answer2 = bytes(st(data2["terminal"], P, op, 1)).hex()
            check_sha(answer2, data2)
    store(10, answer1, answer2)


def record_11():
    """Record 11: State Echo and Masked Parity Volume."""
    data1, data2 = load_files(11)
    data2 = only_file(data2)
    C = data1["compound-traces.json"]
    R = data1["recording.json"]
    S = C["states"]
    I = C["input_symbols"]
    T = C["traces"]
    out = {}
    for t in T:
        k = (t["start"], t["inputs"][0])
        assert out.setdefault(k, t["outputs"][0]) == t["outputs"][0]
    sc = defaultdict(Counter)
    for t in T:
        k = (t["start"], t["inputs"][0])
        if len(t["inputs"]) == 1:
            sc[k][t["end"]] += 100
            continue
        for n in S:
            if out[n, t["inputs"][1]] == t["outputs"][1]:
                sc[k][n] += 1
    nx = {k: c.most_common(1)[0][0] for k, c in sc.items()}
    for it in range(5):
        sc2 = defaultdict(Counter)
        for t in T:
            s = t["start"]
            P = [s]
            for i, o in zip(t["inputs"], t["outputs"]):
                P.append(nx[P[-1], i])
            P[-1] == t["end"]
            for j, i in enumerate(t["inputs"]):
                for n in S:
                    g = 0
                    q = n
                    for i2, o2 in zip(t["inputs"][j + 1 :], t["outputs"][j + 1 :]):
                        g += out[q, i2] == o2
                        q = nx[q, i2]
                    g += 3 * (q == t["end"])
                    sc2[P[j], i][n] += g
        nn = {k: c.most_common(1)[0][0] for k, c in sc2.items()}
        nx = nn
    bad = Counter()
    for t in T:
        q = t["start"]
        for j, (i, o) in enumerate(zip(t["inputs"], t["outputs"])):
            bad[j, out[q, i] == o] += 1
            q = nx[q, i]
        bad["end", q == t["end"]] += 1
    q = R["initial"]
    s = ""
    for o in R["encoded"]:
        c = [i for i in I if out[q, i] == o]
        assert len(c) == 1
        s += c[0]
        q = nx[q, c[0]]
    answer1 = (
        s
        + "|"
        + hashlib.sha256(
            "\n".join(
                (f"{q},{i},{out[q, i]},{nx[q, i]}" for q in S for i in I)
            ).encode()
        ).hexdigest()
    )
    src = []
    mk = []
    for o in range(7):
        b = max(
            (
                (
                    Counter((p[o] ^ l[s] for l, p in data2["probes"])).most_common(1)[
                        0
                    ][1],
                    Counter((p[o] ^ l[s] for l, p in data2["probes"])).most_common(1)[
                        0
                    ][0],
                    s,
                )
                for s in range(7)
            )
        )
        src.append(b[2])
        mk.append(b[1])
    answer2 = ""
    for r in data2["target"]:
        l = [None] * 7
        for o in range(7):
            if r[o] is not None:
                l[src[o]] = r[o] ^ mk[o]
        x = 0
        for v in l:
            x ^= v or 0
        l = [x if v is None else v for v in l]
        answer2 += bytes(l[:6]).decode()
    check_sha(answer2, data2)
    store(11, answer1, answer2)


def record_12():
    """Record 12: Sheared Codebook and Serial Operators."""
    data1, data2 = load_files(12)
    data2 = only_file(data2)
    C = data1["capture.json"]
    K = data1["codebook-calibration.json"]

    def enc(n):
        d = [n >> 3 & 1, n >> 2 & 1, n >> 1 & 1, n & 1]
        w = [0] * 8
        w[3], w[5], w[6], w[7] = d
        w[1] = w[3] ^ w[5] ^ w[7]
        w[2] = w[3] ^ w[6] ^ w[7]
        w[4] = w[5] ^ w[6] ^ w[7]
        return w[1:]

    m = []
    for o in range(7):
        r = sorted(
            (
                (sum((enc(n)[s] ^ x != b[o] for n, b in K["training"])), s, x)
                for s in range(7)
                for x in (0, 1)
            )
        )
        m.append(r[0][1:])
    W = C["word_count"]
    pl = {d["tag"]: d["actual_plane"] for d in K["plane_tags"]}
    g = [[0] * 7 for _ in range(W)]
    for i, t in enumerate(C["planes"]):
        for j in range(W):
            o = pl[t]
            s, x = m[o]
            g[j][s] = int(C["bits"][i * W + j]) ^ x
    nib = []
    for w in g:
        s = 0
        for i in range(7):
            if w[i]:
                s ^= i + 1
        if s:
            w[s - 1] ^= 1
        nib.append(w[2] << 3 | w[4] << 2 | w[5] << 1 | w[6])
    b = bytes((nib[i] << 4 | nib[i + 1] for i in range(0, W, 2)))
    answer1 = (
        b[:-4].decode()
        + "|"
        + join_values((s for s, _ in m))
        + "|"
        + join_values((x for _, x in m), "")
    )
    p = data2["p"]
    f = {}
    G = defaultdict(list)
    for l, x, y in data2["probes"]:
        G[l].append((x, y))
    for l, v in G.items():
        c = Counter()
        for (x, y), (u, w) in itertools.combinations(v, 2):
            if x != u:
                a = (y - w) * pow(x - u, -1, p) % p
                c[a, (y - a * x) % p] += 1
        f[l] = c.most_common(1)[0][0]
    x = data2["terminal"]
    for l in reversed(data2["program"]):
        a, b = f[l]
        x = (x - b) * pow(a, -1, p) % p
    check_sha(str(x), data2)
    store(12, answer1, str(x))


def record_13():
    """Record 13: State Bus and Reversible Loom."""
    data1, data2 = map(only_file, load_files(13))
    f = {}
    for s, i, o, n in data1["probes"]:
        f[s, o] = (i, n)
    q = 0
    answer1 = ""
    for o in data1["target"]:
        i, q = f[q, o]
        answer1 += str(i)
    check_sha(answer1, data1)
    W = data2["width"]
    M = (1 << W) - 1
    rl = lambda x, r: (x << r | x >> W - r) & M if r else x

    def F(x, R):
        l = rl(x, 1)
        r = rl(x, W - 1)
        o = 0
        for k in range(8):
            if R >> k & 1:
                o |= (l if k & 4 else ~l) & (x if k & 2 else ~x) & (r if k & 1 else ~r)
        return o & M

    c = []
    for R in range(256):
        P = []
        for e in data2["calibration"]:
            a, b = e["initial"]
            for _ in range(e["steps"]):
                a, b = (b, a ^ F(b, R))
            P.append((a, b, e["exported"]))
        for r in range(W):
            if all(([rl(a, r), rl(b, r)] == e for a, b, e in P)):
                a, b = [rl(x, (W - r) % W) for x in data2["exported_terminal"]]
                for _ in range(data2["main_steps"]):
                    a, b = (b ^ F(a, R), a)
                c += [(answer1, join_values((R, z, a, b))) for z in (r, (W - r) % W)]
    pick_by_next_record(13, c)


def record_14():
    """Record 14: Noncommuting Operations and Spectrum Card."""
    data1, data2 = load_files(14)
    data1 = only_file(data1)
    p = data1["p"]
    f = {}
    G = defaultdict(list)
    for l, x, y in data1["probes"]:
        G[l].append((x, y))
    for l, v in G.items():
        i = Counter((k for x, y in v for k in range(5) if x[k] != y[k])).most_common(1)[
            0
        ][0]
        best = Counter()
        for (x, y), (u, w) in itertools.combinations(v, 2):
            d1 = (y[i] - x[i]) % p
            d2 = (w[i] - u[i]) % p
            for j in range(5):
                if j != i and x[j] != u[j]:
                    a = (d1 - d2) * pow(x[j] - u[j], -1, p) % p
                    best[i, j, a, (d1 - a * x[j]) % p] += 1
        f[l] = best.most_common(1)[0][0]
    c = data1["terminal"][:]
    for l in reversed(data1["program"]):
        i, j, a, b = f[l]
        c[i] = (c[i] - a * c[j] - b) % p
    answer1 = join_values(c)
    check_sha(answer1, data1)
    K = data2["terminal-card.json"]

    def wav(n):
        r = base64.b64decode(data2[n]["base64"])
        return np.frombuffer(r[44:], "<i2").astype(float)

    t = wav("training.wav")
    m = wav("recording.wav")
    fs = 8000
    TS = K["training_symbols"]
    n = len(t) // 32
    fac = n / K["nominal_training_samples"]
    fr = np.array(K["nominal_frequency_candidates"], float)

    def en(x, fr=fr, fac=fac):
        k = np.arange(len(x))
        return abs(
            np.exp(-2j * np.pi * np.outer(fr / fac / fs, k)) @ (x * np.hanning(len(x)))
        ) / len(x)

    for fc in (fac, 1 / fac):
        pass
    cb = {}
    for i, s in enumerate(TS):
        e = en(t[i * n : (i + 1) * n])
        o = np.argsort(e)[::-1]
        cb[s] = tuple(sorted(o[:2]))
        if i < 4:
            pass
    al = K["alphabet"]
    ic = {v: k for k, v in cb.items()}
    k = np.arange(len(m))
    cum = np.concatenate(
        [
            np.zeros((len(fr), 1)),
            np.cumsum(np.exp(-2j * np.pi * np.outer(fr / fac / fs, k)) * m, axis=1),
        ],
        axis=1,
    )
    N = 6 + 64 + 7
    res = []

    def dec(st, durs):
        b = st + np.concatenate([[0], np.cumsum(durs)])
        if b[-1] > len(m):
            return None
        return abs(cum[:, b[1:]] - cum[:, b[:-1]]) / durs

    [cb[s] for s in K["sync"]]
    for base in range(400, 800):
        for d in K["actual_duration_delta_candidates"]:
            for first in (0, 1):
                du = np.array([base + d * ((i + first) % 2) for i in range(N)])
                if du.sum() > len(m) or du.sum() < len(m) - 3000:
                    continue
                for st in range(0, 601, 8):
                    E = dec(st, du)
                    if E is None:
                        continue
                    res.append((np.sort(E, axis=0)[-2:].sum(), base, d, first, st))
    res.sort(reverse=True)
    _, b0, d, first, st0 = res[0]
    seen = set()
    for _, base, d, first, st in res[:200]:
        du = np.array([base + d * ((i + first) % 2) for i in range(N)])
        E = dec(st, du)
        o = np.argsort(E, axis=0)[-2:]
        s = "".join((ic.get(tuple(sorted(o[:, i])), "?") for i in range(N)))
        if s in seen:
            continue
        seen.add(s)
        msg = s[6:70]
        v = 0
        for ch in s[70:]:
            v = v * 32 + max(0, al.find(ch))
        ok = v == zlib.crc32(msg.encode())
        if ok:
            answer2 = (
                msg
                + "|"
                + join_values((f"{int(fr[cb[c][0]])}/{int(fr[cb[c][1]])}" for c in al))
            )
            store(14, answer1, answer2)
            break


def record_15():
    """Record 15: Column Cipher and Balanced Severance."""
    data1, data2 = map(only_file, load_files(15))

    def sol(pr):
        c = []
        for o in range(7):
            for s in range(7):
                m = {}
                ok = 1
                for x, y in pr:
                    for k in range(0, len(x), 7):
                        if m.setdefault(x[k + s], y[k + o]) != y[k + o]:
                            ok = 0
                if ok and len(set(m.values())) == len(m):
                    c.append((o, s, m))
        return c

    c = sol(data1["probes"])
    al = {}
    pos = {}
    for o, s, m in c:
        al.update(m)
        pos[o] = s
    inv = {v: k for k, v in al.items()}
    t = data1["target"]
    r = ""
    for k in range(0, len(t), 7):
        b = [""] * 7
        for o in range(7):
            b[pos[o]] = inv[t[k + o]]
        r += "".join(b)
    answer1 = r[: data1["length"]]
    check_sha(answer1, data1)
    n = 22
    W = [[0] * n for _ in range(n)]
    for a, b, w in data2["edges"]:
        W[a][b] += w
        W[b][a] += w
    best = None
    for S in itertools.combinations(range(1, n), 10):
        S = (0,) + S
        st = set(S)
        if any(
            (
                sum((v in st for v in q["vertices"])) != q["left_count"]
                for q in data2["quotas"]
            )
        ):
            continue
        c = sum((W[a][b] for a in S for b in range(n) if b not in st))
        if best is None or (c, S) < best:
            best = (c, S)
    answer2 = f"{best[0]}|{join_values(best[1])}"
    store(15, answer1, answer2)


def record_16():
    """Record 16: Interaction Ghost and Unwritten Parities."""
    data1, data2 = map(only_file, load_files(16))
    p = 1000003
    R = data1["rows"]
    b = data1["bound"]
    sols = set()

    def row(x, i, j):
        return [1] + x + [x[i] * x[j]]

    for it in range(400):
        for i, j in itertools.combinations(range(6), 2):
            S = random.sample(R, 8)
            c = solve_mod(
                [
                    [v % p for v in row(r["features"], i, j)] + [r["output"] % p]
                    for r in S
                ],
                p,
            )
            if not c:
                continue
            c = [v - p if v > p // 2 else v for v in c]
            if max(map(abs, c)) > b or c[-1] == 0:
                continue
            bad = sorted(
                (
                    r["id"]
                    for r in R
                    if sum((u * v for u, v in zip(c, row(r["features"], i, j))))
                    != r["output"]
                )
            )
            if len(bad) <= 14:
                sols.add(f"{i},{j}|{join_values(c)}|{join_values(bad)}")
    answer1 = sols.pop()
    n = 169
    M = []
    for q in data2["parities"]:
        v = 0
        z = q["parity"]
        for c in q["cells"]:
            if str(c) in data2["known"]:
                z ^= data2["known"][str(c)]
            else:
                v ^= 1 << c
        M.append(v | z << n)
    for q in range(n):
        k = next((r for r in M if r >> q & 1 and r & (1 << q) - 1 == 0), None)
        if k is None:
            continue
        M = [r ^ k if r is not k and r >> q & 1 else r for r in M]
    s = [None] * n
    for k, v in data2["known"].items():
        s[int(k)] = v
    for r in M:
        v = r & (1 << n) - 1
        if v and v & v - 1 == 0:
            s[v.bit_length() - 1] = r >> n
    answer2 = join_values(s, "")
    store(16, answer1, answer2)


def record_17():
    """Record 17: Network Projection and Matching Vault."""
    data1, data2 = load_files(17)
    data1 = only_file(data1)
    n = 25
    p = 1000003
    L = data1["label_calibration"]
    perm = [
        Counter((l.index(r[o]) if r[o] in l else -1 for l, r in L)).most_common(1)[0]
        for o in range(n)
    ]
    perm = [x for x, _ in perm]
    assert sorted(perm) == list(range(n))
    P = data1["probe_tests"]
    adj = [None] * n
    for o in range(n):
        while 1:
            S = random.sample(P, n)
            c = solve_mod(
                [[v % p for v in t["probe"]] + [t["measured"][o] % p] for t in S], p
            )
            if (
                c
                and all((v in (0, 1) for v in c))
                and (
                    sum(
                        (
                            sum((a * b for a, b in zip(c, t["probe"])))
                            != t["measured"][o]
                            for t in P
                        )
                    )
                    <= 6
                )
            ):
                break
        adj[perm[o]] = c
    assert all((adj[i][j] == adj[j][i] for i in range(n) for j in range(n))) and (
        not any((adj[i][i] for i in range(n)))
    )
    N = data1["nodes"]
    answer1 = (
        join_values(
            (f"{N[i]}>{N[j]}" for i in range(n) for j in range(i + 1, n) if adj[i][j])
        )
        + "|"
        + join_values(perm)
    )
    C = data2["right-register.json"]
    T = []
    for o in range(5):
        T.append(
            max(
                (
                    (c, s, g, k)
                    for s in range(5)
                    for g in (1, -1)
                    for k, c in [
                        Counter(
                            (r[o] - g * l[s] for l, r in C["calibration"])
                        ).most_common(1)[0]
                    ]
                )
            )
        )
    m = []
    for l in data2["left-register.json"]["records"]:
        w = [g * l["signature"][s] + k for _, s, g, k in T]
        c = [
            r["id"]
            for r in C["records"]
            if sum((a == b for a, b in zip(w, r["signature"]))) >= 4
        ]
        assert len(c) == 1, c
        m.append(f"{l['id']}:{c[0]}")
    answer2 = join_values(sorted(m))
    store(17, answer1, answer2)


def record_18():
    """Record 18: Unglossed Register and Prism Matrix."""
    sys.setrecursionlimit(10000)
    data1, data2 = load_files(18)
    X = data1["compound-lexicon.json"]
    Y = data1["long-inscription.json"]
    ex = [(e["gloss"], e["encoded"]) for e in X["examples"]]
    D = {s: None for s in X["symbols"]}

    def parses(g, e, D):
        for a in (2, 3, 4):
            for b in (2, 3, 4):
                c = len(e) - a - b
                if 2 <= c <= 4:
                    w = (e[:a], e[a : a + b], e[a + b :])
                    m = {}
                    if all((m.setdefault(s, t) == t for s, t in zip(g, w))) and all(
                        (D[s] is None or t in D[s] for s, t in zip(g, w))
                    ):
                        yield w

    def prop(D):
        ch = 1
        while ch:
            ch = 0
            for g, e in ex:
                ps = list(parses(g, e, D))
                if not ps:
                    return None
                for i, s in enumerate(g):
                    n = {w[i] for w in ps}
                    if D[s] is None or len(n & D[s]) < len(D[s]):
                        D[s] = n if D[s] is None else n & D[s]
                        ch = 1
            f = [next(iter(v)) for v in D.values() if v and len(v) == 1]
            for s in D:
                if D[s] is None:
                    continue
                own = D[s]
                n = {
                    w
                    for w in own
                    if not any(
                        (
                            w.startswith(x) or x.startswith(w)
                            for x in f
                            if not len(own) == 1
                        )
                    )
                }
                if not n:
                    return None
                if len(n) < len(own):
                    D[s] = n
                    ch = 1
            if len(set(f)) < len(f):
                return None
        return D

    def decode(D):
        e = Y["encoded"]
        r = ""
        i = 0
        inv = {next(iter(v)): k for k, v in D.items()}
        while i < len(e):
            for l in (2, 3, 4):
                if e[i : i + l] in inv:
                    r += inv[e[i : i + l]]
                    i += l
                    break
            else:
                return None
        return (
            r
            if len(r) == Y["symbol_count"] and zlib.crc32(r.encode()) == Y["crc32"]
            else None
        )

    out = []

    def go(D):
        D = prop(D)
        if D is None:
            return
        o = [s for s in D if len(D[s]) > 1]
        if not o:
            r = decode(D)
            if r:
                out.append(
                    r + "|" + join_values((next(iter(D[s])) for s in X["symbols"]))
                )
            return
        s = min(o, key=lambda s: len(D[s]))
        for w in D[s]:
            go({**{k: set(v) for k, v in D.items()}, s: {w}})

    go(D)
    answer1 = out[0]
    C = data2["calibration.json"]
    V = data2["capture.json"]
    p = C["modulus"]
    pm = [
        Counter(
            (
                (
                    l["canonical"].index(l["exported"][o])
                    if l["exported"][o] in l["canonical"]
                    else -1
                )
                for l in C["channel_labels"]
            )
        ).most_common(1)[0][0]
        for o in range(6)
    ]
    S = C["samples"]
    M = [None] * 6
    for o in range(6):
        best = (99,)
        for _ in range(3000):
            c = solve_mod(
                [s["stimulus"] + [1, s["exported"][o]] for s in random.sample(S, 7)], p
            )
            if c:
                e = sum(
                    (
                        (
                            sum((a * b for a, b in zip(c, s["stimulus"] + [1])))
                            - s["exported"][o]
                        )
                        % p
                        != 0
                        for s in S
                    )
                )
                if e < best[0]:
                    best = (e, c)
        M[pm[o]] = best[1]
    bad = sorted(
        (
            s["id"]
            for s in S
            if any(
                (
                    (
                        sum((a * b for a, b in zip(M[pm[o]], s["stimulus"] + [1])))
                        - s["exported"][o]
                    )
                    % p
                    for o in range(6)
                )
            )
        )
    )
    prev = V["initial_feedback"]
    r = ""
    for b in V["blocks"]:
        y = [0] * 6
        for o in range(6):
            y[pm[o]] = b[o]
        x = solve_mod([M[i][:6] + [(y[i] - M[i][6]) % p] for i in range(6)], p)
        r += "".join((V["alphabet"][(a - q) % p] for a, q in zip(x, prev)))
        prev = y
    for k in range(6):
        if zlib.crc32(r[: len(r) - k].encode()) == V["crc32"]:
            answer2 = r[: len(r) - k] + "|" + join_values(bad)
            store(18, answer1, answer2)


def record_19():
    """Record 19: Feedback Alphabet and Sable Grammar: Fractured Dialects."""
    data1, data2 = map(only_file, load_files(19))
    P = data1["probes"]
    p = 251
    best = (99,)
    for per in range(5, 11):
        for a in range(p):
            k = [Counter() for _ in range(per)]
            for m, c in P:
                q = 0
                for i in range(1, len(m)):
                    k[i % per][(c[i] - m[i] - a * c[i - 1]) % p] += 1
            e = sum((sum(x.values()) - x.most_common(1)[0][1] for x in k))
            if e < best[0]:
                best = (e, per, a, [x.most_common(1)[0][0] for x in k])
    _, per, a, K = best
    v = Counter(((c[0] - m[0] - K[0]) % p for m, c in P))
    iv = v.most_common(1)[0][0]
    pr = None
    r = []
    for i, c in enumerate(data1["target"]):
        r.append((c - K[i % per] - (iv if i == 0 else a * pr)) % p)
        pr = c
    answer1 = bytes(r).decode()
    check_sha(answer1, data1)
    TN = {"um": "present", "es": "future", "ak": "past"}
    V = defaultdict(Counter)
    N = defaultdict(Counter)
    bad = 0

    def an(u):
        w = u.split()
        s = [x for x in w if x[:2] == "qu" and x[-2:] in ("il", "or")]
        o = [x for x in w if x[:2] == "za" and x[-2:] in ("il", "or")]
        v = [x for x in w if x[-2:] in TN]
        assert len(s) == len(o) == len(v) == 1, u
        f = lambda x: (
            ("one", x[2:-2])
            if x[-2:] == "il"
            else ("many", x[2:-3] if x[-3] == "v" else x[2:-2] + "*")
        )
        return (f(s[0]), (v[0][:-2], TN[v[0][-2:]]), f(o[0]))

    for e in data2["examples"]:
        s, v, o = an(e["utterance"])
        g = e["gloss"]
        bad += (s[0], o[0], v[1]) != (g[1], g[4], g[5])
        if g[0] != "?":
            N[s[1]][g[0]] += 1
        if g[3] != "?":
            N[o[1]][g[3]] += 1
        if g[2] != "?":
            V[v[0]][g[2]] += 1
    T = lambda c: c.most_common(1)[0][0]
    r = []
    for q in data2["queries"]:
        s, v, o = an(q)
        r.append("-".join([T(N[s[1]]), s[0], T(V[v[0]]), T(N[o[1]]), o[0], v[1]]))
    answer2 = "|".join(r)
    store(19, answer1, answer2)


def record_20():
    """Record 20: Causal Order and Phase Mesh."""
    data1, data2 = map(only_file, load_files(20))
    ev = data1["events"]
    bef = set(map(tuple, data1["precedence"]))
    for k in ev:
        for i in ev:
            if (i, k) in bef:
                for j in ev:
                    if (k, j) in bef:
                        bef.add((i, j))
    lo = {e: sum(((x, e) in bef for x in ev)) for e in ev}
    hi = {e: 23 - sum(((e, x) in bef for x in ev)) for e in ev}
    G = []
    for g in data1["groups"]:
        m = sorted(g["members"])
        c = []
        for t in itertools.product(*[range(lo[e], hi[e] + 1) for e in m]):
            if (
                sum(t) == g["slot_sum"]
                and sum(((i + 1) * x for i, x in enumerate(t))) == g["weighted"]
                and (len(set(t)) == 4)
                and all(
                    (
                        t[i] < t[j] or (m[i], m[j]) not in bef
                        for i in range(4)
                        for j in range(4)
                    )
                )
            ):
                c.append(dict(zip(m, t)))
        G.append(c)
    G.sort(key=len)
    out = []

    def go(i, p):
        if i == 6:
            s = join_values(sorted(p, key=p.get))
            if zlib.crc32(s.encode()) == data1["order_crc32"]:
                out.append(s)
            return
        us = set(p.values())
        for c in G[i]:
            if us & set(c.values()):
                continue
            if any(
                (
                    (a, b) in bef and x > y or ((b, a) in bef and y > x)
                    for a, x in c.items()
                    for b, y in p.items()
                )
            ):
                continue
            go(i + 1, {**p, **c})

    go(0, {})
    answer1 = out[0]
    p = data2["modulus"]
    N = data2["nodes"]
    d = {}
    for r in data2["readings"]:
        d[r["a"], r["b"]] = r["delta"]
        d[r["b"], r["a"]] = -r["delta"] % p
    r0, v0 = data2["anchor"]
    ph = {r0: v0}
    for n in N:
        if n != r0:
            c = Counter(((d[r0, k] + d[k, n]) % p for k in N if k not in (r0, n)))
            c[d[r0, n]] += 1
            ph[n] = (v0 + c.most_common(1)[0][0]) % p
    for _ in range(5):
        ph = {
            n: (
                v0
                if n == r0
                else Counter(((ph[k] + d[k, n]) % p for k in N if k != n)).most_common(
                    1
                )[0][0]
            )
            for n in N
        }
    bad = sorted(
        (
            r["id"]
            for r in data2["readings"]
            if (ph[r["b"]] - ph[r["a"]]) % p != r["delta"]
        )
    )
    answer2 = join_values((ph[n] for n in N)) + "|" + join_values(bad)
    store(20, answer1, answer2)


def record_21():
    """Record 21: Red Dispatch: Shared Rig and Parity-Coupled Permutation."""
    data1, data2 = map(only_file, load_files(21))
    jb = data1["jobs"]
    ids = [j["id"] for j in jb]
    O = []
    for c, cr in enumerate(data1["crews"]):
        o = []
        for a in range(14):
            for b in range(14):
                fa, fb = (data1["fees"][c][a], data1["fees"][c][b])
                if a == b or fa is None or fb is None:
                    continue
                s = max(jb[a]["earliest"], cr["ready"] + data1["initial_travel"][c][a])
                f = s + jb[a]["duration"]
                s2 = max(jb[b]["earliest"], f + data1["transfer_time"][a][b])
                f2 = s2 + jb[b]["duration"]
                if f > jb[a]["latest_finish"] or f2 > jb[b]["latest_finish"]:
                    continue
                r1 = (1 << f) - (1 << s) if jb[a]["equipment"] else 0
                r2 = (1 << f2) - (1 << s2) if jb[b]["equipment"] else 0
                assert not r1 & r2
                o.append(
                    (
                        fa
                        + fb
                        + data1["transfer_fee"][a][b]
                        + data1["initial_travel"][c][a] * data1["travel_charge"],
                        (a, b),
                        1 << a | 1 << b,
                        r1 | r2,
                    )
                )
        O.append(sorted(o))
    cur = {(0, 0): (0, ())}
    for o in O:
        nx = {}
        for (m, r), (v, h) in cur.items():
            for c, ab, m2, r2 in o:
                if m & m2 or r & r2:
                    continue
                k = (m | m2, r | r2)
                t = (v + c, h + (ab,))
                if k not in nx or t < nx[k]:
                    nx[k] = t
        cur = nx
    v, h = min(cur.values())
    answer1 = (
        "|".join(
            (
                f"{data1['crews'][i]['id']}:{ids[a]}>{ids[b]}"
                for i, (a, b) in enumerate(h)
            )
        )
        + f"|{v}"
    )
    P = data2["probes"]
    n = len(P)
    X = [sum(((x >> i & 1) << k for k, (x, _) in enumerate(P))) for i in range(32)]
    Y = [sum(((y >> i & 1) << k for k, (_, y) in enumerate(P))) for i in range(32)]
    pc = lambda v: bin(v).count("1")

    def fit(o, q):
        z = Y[o] ^ Y[q]
        r = []
        for i, j in itertools.combinations(range(32), 2):
            d = pc(z ^ X[i] ^ X[j])
            r.append((min(d, n - d), (i, j), int(d > n - d)))
        return sorted(r)[:2]

    f1 = fit(0, 1)
    f2 = fit(0, 2)
    p0 = (set(f1[0][1]) & set(f2[0][1])).pop()
    pi = [p0]
    rb = [0]
    for o in range(1, 32):
        f = fit(0, o)[0]
        assert p0 in f[1], f
        pi.append(next((i for i in f[1] if i != p0)))
        rb.append(f[2])
    assert sorted(pi) == list(range(32))
    rows = []
    for x, y in P:
        t = sum(((y >> o ^ x >> pi[o] ^ rb[o]) & 1 for o in range(32)))
        rows.append(x | 1 << 32 | int(t > 16) << 33)
        assert t <= 2 or t >= 30
    R = rows[:]
    piv = []
    for q in range(33):
        k = next((i for i in range(len(piv), len(R)) if R[i] >> q & 1), None)
        if k is None:
            continue
        i0 = len(piv)
        R[i0], R[k] = (R[k], R[i0])
        piv.append(q)
        for i in range(len(R)):
            if i != i0 and R[i] >> q & 1:
                R[i] ^= R[i0]
    c = sum(((R[i] >> 33 & 1) << q for i, q in enumerate(piv)))
    b0 = c >> 32
    cc = c & 4294967295
    out = b""
    for y in data2["target"]:
        c2 = []
        for t in (0, 1):
            x = sum(((y >> o & 1 ^ rb[o] ^ t) << pi[o] for o in range(32)))
            if pc(x & cc) & 1 ^ b0 == t:
                c2.append(x.to_bytes(4, "little"))
        out += [c for c in c2 if c.isalnum()][0]
    answer2 = out.decode()
    check_sha(answer2, data2)
    store(21, answer1, answer2)


def record_22():
    """Record 22: Clockwork Oracle: Scrambled Register Bus and Field of Mirrors."""
    data1, data2 = load_files(22)
    C = data1["calibration.json"]
    R = data1["program.json"]
    N = ["XOR", "ADD", "ROL", "SWAP", "MIX", "MUL", "XORMIX"]

    def run(r, P, op, rev=0):
        r = r[:]
        for o, a, b in reversed(P) if rev else P:
            k = op[o]
            if k == "XOR":
                r[a] ^= b
            elif k == "ADD":
                r[a] = r[a] + (-b if rev else b) & 255
            elif k == "ROL":
                s = (-b if rev else b) % 8
                r[a] = (r[a] << s | r[a] >> 8 - s) & 255
            elif k == "SWAP":
                r[a], r[b] = (r[b], r[a])
            elif k == "MIX":
                r[a] = r[a] + (-r[b] if rev else r[b]) & 255
            elif k == "MUL":
                r[a] = r[a] * (pow(b | 1, -1, 256) if rev else b | 1) & 255
            else:
                r[a] ^= r[b]
        return r

    T = [
        (
            list(bytes.fromhex(t["before"])),
            t["instructions"],
            list(bytes.fromhex(t["exported_after"])),
        )
        for t in C["compound_traces"]
    ]
    P = R["instructions"]
    ops = sorted({p[0] for p in P})
    n = 20
    for pm in itertools.permutations(N):
        op = dict(zip(ops, pm))
        c = [set(range(n)) for _ in range(n)]
        try:
            for b, q, e in T:
                a = run(b, q, op)
                if sorted(a) != sorted(e):
                    break
                c = [{j for j in c[i] if a[j] == e[i]} for i in range(n)]
            else:
                bus = [min(x) for x in c]
                t = [0] * n
                for i, v in enumerate(bytes.fromhex(R["exported_terminal"])):
                    t[bus[i]] = v
                z = run(t, P, op, 1)
                assert run(z, P, op) == t
                answer1 = (
                    bytes(z).hex()
                    + "|"
                    + join_values(bus)
                    + "|"
                    + join_values((f"{o}:{op[o]}" for o in ops))
                )
        except IndexError:
            pass
    K = data2["bench.json"]
    lo, hi = K["prime_interval"]
    pr = [
        (sum(((a * b + c - r) % q == 0 for a, b, c, r in K["register_tests"])), q)
        for q in range(lo, hi + 1)
        if all((q % d for d in range(2, 257)))
    ]
    p = max(pr)[1]
    c = Counter()
    for (x, y), (u, w) in itertools.combinations(K["tag_calibration"], 2):
        g = (y - w) * pow(x - u, -1, p) % p
        c[g, (y - g * x) % p] += 1
    g, b = c.most_common(1)[0][0]
    M = data2["mirrors.json"]
    d = M["degree"]
    rows = [
        (
            (r["tag"] - b) * pow(g, -1, p) % p,
            sum(r["pair"]) % p,
            r["pair"][0] * r["pair"][1] % p,
        )
        for r in M["rows"]
    ]
    while 1:
        s = solve_mod(
            [
                [pow(x, i, p) for i in range(d + 1)] + [y]
                for x, y, _ in random.sample(rows, d + 1)
            ],
            p,
        )
        if s and sum((poly_eval(s, x, p) != y for x, y, _ in rows)) <= 8:
            break
    bad = sorted((x for x, y, _ in rows if poly_eval(s, x, p) != y))
    gd = [r for r in rows if r[0] not in bad]
    m = 2 * d + 1
    q = solve_mod([[pow(x, i, p) for i in range(m)] + [z] for x, _, z in gd[:m]], p)
    assert all((poly_eval(q, x, p) == z for x, _, z in gd))
    D = [
        (sum((s[i] * s[k - i] for i in range(d + 1) if 0 <= k - i <= d)) - 4 * q[k]) % p
        for k in range(m)
    ]
    lead = next((r for r in range(p) if r * r % p == D[-1]))
    h = [0] * (d + 1)
    h[d] = lead
    iv = pow(2 * lead, -1, p)
    for k in range(d - 1, -1, -1):
        t = sum(
            (
                h[i] * h[d + k - i]
                for i in range(k + 1, d)
                if 0 <= d + k - i <= d and d + k - i > k
            )
        )
        h[k] = (D[d + k] - t) * iv % p
    i2 = pow(2, -1, p)
    u = [(a + e) * i2 % p for a, e in zip(s, h)]
    v = [(a - e) * i2 % p for a, e in zip(s, h)]
    assert all(
        (
            {poly_eval(u, x, p), poly_eval(v, x, p)} == {r for r in rr["pair"]}
            for x, rr in zip([r[0] for r in rows], M["rows"])
            if x not in bad
        )
    )
    u, v = sorted([u, v])
    answer2 = f"{p},{g},{b}|{join_values(u)}|{join_values(v)}|{join_values(bad)}"
    store(22, answer1, answer2)


def record_23():
    """Record 23: Sequence Alignment and Quiet Carrier: Overlapping Frames."""
    data1, data2 = load_files(23)
    data1 = only_file(data1)
    f, s = (data1["first"], data1["second"])
    n, m = (len(f), len(s))
    C = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            o = []
            if i < n:
                o.append(data1["deletion"][f[i]] + C[i + 1][j])
            if j < m:
                o.append(data1["insertion"][s[j]] + C[i][j + 1])
            if i < n and j < m:
                o.append(data1["substitution"][f[i]][s[j]] + C[i + 1][j + 1])
            C[i][j] = min(o) if o else 0
    i = j = 0
    r = ""
    while i < n or j < m:
        if i < n and C[i][j] == data1["deletion"][f[i]] + C[i + 1][j]:
            r += "D"
            i += 1
        elif j < m and C[i][j] == data1["insertion"][s[j]] + C[i][j + 1]:
            r += "I"
            j += 1
        else:
            r += "M"
            i += 1
            j += 1
    answer1 = f"{C[0][0]}|{r}"
    R = data2["receiver.json"]
    w = lambda k: np.frombuffer(base64.b64decode(data2[k]["base64"]), "<i2").astype(
        float
    )
    p = w("pilot.i16")
    x = w("capture.i16")
    sg = np.sign(p)
    runs = [len(list(g)) for _, g in itertools.groupby(sg)]
    base = min(runs)
    per = [i + 1 for i, v in enumerate(runs) if v > base]
    per = per[0]
    nb = 16 + R["payload_bytes"] * 14
    nc = nb * 31
    le = np.array([base + ((i + 1) % per == 0) for i in range(nc)])
    st = np.concatenate([[0], np.cumsum(le)])
    cum = np.concatenate([[0], np.cumsum(x)])
    sy = np.array([1 if c == "1" else -1 for c in R["sync"]])
    res = []

    def bits(ci, s0):
        if s0 + st[-1] > len(x):
            return None
        c = (cum[s0 + st[1:]] - cum[s0 + st[:-1]]).reshape(nb, 31)
        return c @ np.array(R["chip_candidates"][ci], float)

    for ci in range(10):
        for s0 in range(*R["start_interval"]):
            b = bits(ci, s0)
            if b is None:
                break
            res.append((abs(b[:16] @ sy), ci, s0, np.sign(b[:16] @ sy)))
    res.sort(reverse=True)
    for v, ci, s0, pol in res[:60]:
        b = (bits(ci, s0) * pol > 0).astype(int)
        if sum(b[:16] * 2 - 1 != sy):
            continue
        P = b[16:].reshape(7, -1).T
        o = []
        for q in P:
            q = list(q)
            e = 0
            for k in range(7):
                if q[k]:
                    e ^= k + 1
            if e:
                q[e - 1] ^= 1
            o.append(q[2] << 3 | q[4] << 2 | q[5] << 1 | q[6])
        d = bytes((o[k] << 4 | o[k + 1] for k in range(0, len(o), 2)))
        ok = zlib.crc32(d[:-4]) == int.from_bytes(d[-4:], "big")
        if ok:
            store(23, answer1, d[:-4].decode())
            break


def record_24():
    """Record 24: Mixed Radix and Feedback Cell."""
    data1, data2 = map(only_file, load_files(24))
    bs = data1["bases"]

    def dg(n):
        r = []
        for b in bs:
            r.append(n % b)
            n //= b
        return r

    P = [(dg(n), v) for n, v in data1["probes"]]
    pm = [
        [s for s in range(11) if all((d[s] == v[o] for d, v in P))] for o in range(11)
    ]
    x = [0] * 11
    for o in range(11):
        x[pm[o][0]] = data1["target"][o]
    n = 0
    for b, d in reversed(list(zip(bs, x))):
        n = n * b + d
    answer1 = str(n)
    check_sha(answer1, data1)
    p = data2["p"]
    c = Counter()
    for u, v in itertools.combinations(data2["probes"], 2):
        s = solve_mod([[u[0], u[1], u[2]], [v[0], v[1], v[2]]], p)
        if s:
            c[tuple(s)] += 1
    a, b = c.most_common(1)[0][0]
    s = data2["terminal"]
    for i in reversed(data2["inputs"]):
        s = (s - b * i) * pow(a, -1, p) % p
    check_sha(str(s), data2)
    store(24, answer1, str(s))


def record_25():
    """Record 25: Composite Register and Congruence Matrix."""
    data1, data2 = map(only_file, load_files(25))
    p = 257
    P = data1["probes"]
    M = []
    for o in range(6):
        while 1:
            c = solve_mod([x + [1, y[o]] for x, y in random.sample(P, 7)], p)
            if (
                c
                and sum(
                    (
                        (sum((a * b for a, b in zip(c, x + [1]))) - y[o]) % p != 0
                        for x, y in P
                    )
                )
                <= 5
            ):
                break
        M.append(c)
    answer1 = "".join(
        (
            bytes(
                solve_mod([M[o][:6] + [(t[o] - M[o][6]) % p] for o in range(6)], p)
            ).decode("latin1")
            for t in data1["target"]
        )
    ).rstrip("\x00")
    check_sha(answer1, data1)
    x = [0] * 5
    N = 1
    for t in data2["tables"]:
        q = t["p"]
        best = {}
        for S in itertools.combinations(t["rows"], 5):
            c = solve_mod(S, q)
            if c and tuple(c) not in best:
                best[tuple(c)] = sum(
                    (
                        (sum((a * b for a, b in zip(c, r))) - r[5]) % q != 0
                        for r in t["rows"]
                    )
                )
        c = sorted(best, key=best.get)
        c = c[0]
        x = [v + N * ((w - v) * pow(N, -1, q) % q) for v, w in zip(x, c)]
        N *= q
    answer2 = join_values(x)
    check_sha(answer2, data2)
    store(25, answer1, answer2)


def record_26():
    """Record 26: Drift Register and Weighted Syntax."""
    data1, data2 = map(only_file, load_files(26))
    cal = {}
    for d in sorted({c["device"] for c in data1["calibration"]}):
        R = [
            (c["reference"], c["raw"]) for c in data1["calibration"] if c["device"] == d
        ]
        r = []
        for g in data1["gain_options"]:
            for p in range(6, 11):
                b, n = Counter((y - g * x - x // p for x, y in R)).most_common(1)[0]
                r.append((n, g, b, p))
        r.sort(reverse=True)
        cal[d] = r[0][1:]
    ev = []
    for e in data1["events"]:
        g, b, p = cal[e["device"]]
        t = (e["raw"] - b) * p // (g * p + 1)
        c = [u for u in range(t - 3, t + 4) if g * u + b + u // p == e["raw"]]
        assert len(c) == 1
        ev.append((c[0], e["id"]))
    assert len({t for t, _ in ev}) == len(ev)
    answer1 = (
        join_values((i for _, i in sorted(ev)))
        + "|"
        + join_values((f"{d}:{join_values(v)}" for d, v in cal.items()), ";")
    )
    T = data2["terminals"]
    n = len(T)
    D = {}
    for i in range(n):
        for s in data2["symbols"]:
            D[i, i + 1, s] = (data2["leaf_costs"][s][T[i]], f"{s}({T[i]})")
    for L in range(2, n + 1):
        for i in range(n - L + 1):
            for p, l, r, c in data2["rules"]:
                for k in range(i + 1, i + L):
                    x = D.get((i, k, l))
                    y = D.get((k, i + L, r))
                    if x and y:
                        v = (c + x[0] + y[0], f"{p}({x[1]},{y[1]})")
                        if (i, i + L, p) not in D or v < D[i, i + L, p]:
                            D[i, i + L, p] = v
    v = D[0, n, data2["root"]]
    answer2 = f"{v[0]}|{v[1]}"
    store(26, answer1, answer2)


def record_27():
    """Record 27: Carry Cipher and Phantom Choir: Detuned Pilot."""
    data1, data2 = load_files(27)
    data1 = only_file(data1)
    p = 257
    P = data1["probes"]
    answer1 = None
    for a in range(1, p):
        for b in range(p):
            c = Counter(((y[0] - a * x[0] - b) % p for x, y in P))
            S0, k = c.most_common(1)[0]
            if k < len(P) - 3:
                continue
            g = 0
            for x, y in P:
                S = S0
                for u, v in zip(x, y):
                    g += (a * u + b + S - v) % p != 0
                    S = (3 * S + 5 * u + v) % p
            if g <= 12:
                S = S0
                r = []
                for v in data1["target"]:
                    u = (v - b - S) * pow(a, -1, p) % p
                    r.append(u)
                    S = (3 * S + 5 * u + v) % p
                if max(r) < 256:
                    t = bytes(r).decode("latin1")
                    if check_sha(t, data1):
                        answer1 = t
    K = data2["receiver-card.json"]

    def w(k):
        x = (
            np.frombuffer(base64.b64decode(data2[k]["base64"])[44:], "<i2")
            .astype(float)
            .reshape(-1, 2)
        )
        return (x[:, 0] - x[:, 1]) / 2

    q = w("pilot.wav")
    x = w("receiver.wav")
    nz = np.abs(q) > 1
    idx = np.flatnonzero(nz)
    br = np.flatnonzero(np.diff(idx) > 10)
    seg = np.split(idx, br + 1)
    L = [s[-1] - s[0] + 1 for s in seg]
    al = K["alphabet"]
    fl = K["low_nominal_hz"]
    fh = K["high_nominal_hz"]
    N = 6 + 48 + 7
    best = []
    cum = None
    for D in itertools.product(range(L[0] - 2, L[0] + 3), range(L[1] - 2, L[1] + 3)):
        fac = (L[0] + L[1]) / 1440
        fr = np.array(fl + fh) / fac
        if cum is None:
            k = np.arange(len(x))
            cum = np.concatenate(
                [
                    np.zeros((12, 1), complex),
                    np.cumsum(np.exp(-2j * np.pi * np.outer(fr / 8000, k)) * x, axis=1),
                ],
                axis=1,
            )
        for first in (0, 1):
            du = np.array([D[(i + first) % 2] for i in range(N)])
            cs = np.concatenate([[0], np.cumsum(du)])
            for s0 in range(0, 1001, 5):
                b = s0 + cs
                if b[-1] > len(x):
                    break
                E = abs(cum[:, b[1:]] - cum[:, b[:-1]]) / du
                l = E[:4].argmax(0)
                h = E[4:].argmax(0)
                best.append(
                    (
                        E[:4].max(0).sum() + E[4:].max(0).sum(),
                        D,
                        first,
                        s0,
                        "".join((al[a * 8 + b] for a, b in zip(l, h))),
                    )
                )
    best.sort(reverse=True)
    for b in best[:300]:
        s = b[4]
        v = 0
        for c in s[54:]:
            v = v * 32 + al.index(c)
        if v == zlib.crc32(s[6:54].encode()):
            store(27, answer1, s[6:54])
            break


def record_28():
    """Record 28: Extension Field Bus and Numbered Shares."""
    data1, data2 = map(only_file, load_files(28))
    P = data1["probes"]
    M = []
    for o in range(7):
        while 1:
            c = solve_gf256([x + [1, y[o]] for x, y in random.sample(P, 8)])
            if c and sum((dot_gf256(c, x + [1]) != y[o] for x, y in P)) <= 11:
                break
        M.append(c)
    answer1 = (
        b"".join(
            (
                bytes(solve_gf256([M[o][:7] + [t[o] ^ M[o][7]] for o in range(7)]))
                for t in data1["target"]
            )
        )
        .rstrip(b"\x00")
        .decode()
    )
    check_sha(answer1, data1)
    p = data2["p"]
    X = {((x * x + 17 * x + 9) % p, (x**3 + 3 * x) % p): x for x in range(1, 101)}
    S = [(X[a, b], y) for a, b, y in data2["shares"] if (a, b) in X]
    while 1:
        c = solve_mod(
            [[pow(x, i, p) for i in range(12)] + [y] for x, y in random.sample(S, 12)],
            p,
        )
        if c and sum((poly_eval(c, x, p) != y for x, y in S)) <= 9:
            break
    answer2 = join_values(c)
    check_sha(answer2, data2)
    store(28, answer1, answer2)


def record_29():
    """Record 29: Overlapping Export and Locked Circuit: Clockwork Labyrinth."""
    data1, data2 = map(only_file, load_files(29))

    def go(sg):
        c = {}
        for s, r, v in data1["records"]:
            for i in range(16):
                o = v[(i - sg * r) % 16]
                if c.setdefault((s + i) % 101, o) != o:
                    return None
        return c

    for sg in (1, -1):
        c = go(sg)
        if c:
            answer1 = join_values((c[i] for i in data1["indices"]))
            check_sha(answer1, data1)
    G = data2["rows"]
    H = len(G)
    W = len(G[0])
    T = {(r, c): G[r][c] for r in range(H) for c in range(W)}
    it = [p for p in sorted(T) if T[p] in "abcABC"]
    ix = {p: i for i, p in enumerate(it)}
    full = (1 << len(it)) - 1
    st = next((p for p in T if T[p] == "S"))

    def held(m, k):
        return sum((1 for p in it if T[p] == k and m >> ix[p] & 1)) - sum(
            (1 for p in it if T[p] == k.upper() and m >> ix[p] & 1)
        )

    def step(s, t):
        p, m, w = s
        yield ("W", (p, m, w), 1)
        for d, (a, b) in (("D", (1, 0)), ("L", (0, -1)), ("R", (0, 1)), ("U", (-1, 0))):
            q = (p[0] + a, p[1] + b)
            x = T.get(q, "#")
            if x == "#":
                continue
            n = m
            v = w
            c = 3 if x == "~" else 1
            if x in "abc":
                n |= 1 << ix[q]
            elif x in "ABC":
                if not m >> ix[q] & 1:
                    if held(m, x.lower()) < 1:
                        continue
                    n |= 1 << ix[q]
            elif x in "1234":
                v ^= 1 << int(x) - 1
            elif x == "!" and w != 15:
                continue
            elif x == "%" and w & 5 != 5:
                continue
            elif x == "?" and (t + c) % 5 > 1:
                continue
            elif x == "X" and (w != 15 or m != full):
                continue
            yield (d, (q, n, v), c)

    L = defaultdict(set)
    L[0].add((st, 0, 0))
    par = defaultdict(list)
    end = None
    for t in range(data2["time_limit"] + 1):
        f = [s for s in L[t] if T[s[0]] == "X"]
        if f:
            end = (t, f)
            break
        for s in L[t]:
            for d, n, c in step(s, t):
                if t + c <= data2["time_limit"]:
                    L[t + c].add(n)
                    par[t + c, n].append((t, s))
    good = set(((end[0], s) for s in end[1]))
    q = list(good)
    while q:
        for z in par.get(q.pop(), []):
            if z not in good:
                good.add(z)
                q.append(z)
    cur = (0, (st, 0, 0))
    r = ""
    while cur[0] < end[0]:
        for d, n, c in sorted(step(cur[1], cur[0])):
            if (cur[0] + c, n) in good:
                r += d
                cur = (cur[0] + c, n)
                break
    answer2 = f"{end[0]}|{r}"
    store(29, answer1, answer2)


def record_30():
    """Record 30: Trajectory Forge and Two Half-Rounds."""
    data1, data2 = map(only_file, load_files(30))
    F = [(f["tick"], set(map(tuple, f["points"]))) for f in data1["frames"]]
    x0, y0 = data1["anchored_position"]
    r = []
    v = data1["velocity_bounds"]
    a = data1["acceleration_bounds"]
    for vx in range(v[0], v[1] + 1):
        for vy in range(v[0], v[1] + 1):
            for ax in range(a[0], a[1] + 1):
                for ay in range(a[0], a[1] + 1):
                    P = [
                        (
                            x0 + vx * t + ax * t * (t - 1) // 2,
                            y0 + vy * t + ay * t * (t - 1) // 2,
                        )
                        for t, _ in F
                    ]
                    n = sum((p in s for p, (_, s) in zip(P, F)))
                    if n >= len(F) - 1:
                        r.append(
                            (
                                n,
                                f"{x0},{y0},{vx},{vy},{ax},{ay}|"
                                + join_values((join_values(p) for p in P), ";"),
                            )
                        )
    r.sort(reverse=True)
    answer1 = r[0][1]
    f = defaultdict(Counter)
    g = defaultdict(Counter)
    for x, y in data2["probes"]:
        L, R = (x >> 4, x & 15)
        l, s = (y >> 4, y & 15)
        f[R][L ^ l] += 1
        g[l][R ^ s] += 1
    f = {k: c.most_common(1)[0][0] for k, c in f.items()}
    g = {k: c.most_common(1)[0][0] for k, c in g.items()}
    o = []
    for y in data2["target"]:
        l, s = (y >> 4, y & 15)
        R = s ^ g[l]
        o.append((l ^ f[R]) << 4 | R)
    answer2 = bytes(o).decode("latin1")
    check_sha(answer2, data2)
    store(30, answer1, answer2)


def record_31():
    """Record 31: Stripe Morgue and Subset Transcript."""
    data1, data2 = load_files(31)
    data2 = only_file(data2)
    p = 257
    G = defaultdict(list)
    for k, v in data1.items():
        if k.startswith("shards/"):
            r = base64.b64decode(v["base64"])
            G[r[:10]].append(
                (
                    r[10],
                    [
                        int.from_bytes(r[11 + 2 * i : 13 + 2 * i], "big")
                        for i in range(20)
                    ],
                    k[7:-4],
                )
            )
    ch = {}
    bad = []
    for g, S in G.items():
        while 1:
            T = random.sample(S, 8)
            C = []
            c0 = solve_mod(
                [[pow(x, i, p) for i in range(8)] + [v[0]] for x, v, _ in T], p
            )
            if c0 and sum((poly_eval(c0, x, p) == v[0] for x, v, _ in S)) >= len(S) - 2:
                break
        C = [
            solve_mod([[pow(x, i, p) for i in range(8)] + [v[c]] for x, v, _ in T], p)
            for c in range(20)
        ]
        b = [
            n
            for x, v, n in S
            if any((poly_eval(C[c], x, p) != v[c] for c in range(20)))
        ]
        assert len(b) == 2, len(b)
        bad += b
        f = bytes((C[c][r] for r in range(8) for c in range(20)))
        n = f[1]
        assert zlib.crc32(f[: 2 + n]) == int.from_bytes(f[2 + n : 6 + n], "big")
        ch[f[0]] = f[2 : 2 + n].decode()
    answer1 = "".join((ch[i] for i in sorted(ch))) + "|" + join_values(sorted(bad))
    w = data2["weights"]
    n = 34
    D = defaultdict(list)

    def half(I):
        r = [(0, 0, 0, 0)]
        for i in I:
            r += [(s + w[i], c + (i + 1) ** 3, k + 1, m | 1 << i) for s, c, k, m in r]
        return r

    for s, c, k, m in half(range(17)):
        D[s, c, k].append(m)
    for s, c, k, m in half(range(17, 34)):
        for q in D.get((data2["sum"] - s, data2["check"] - c, 15 - k), []):
            answer2 = join_values((i for i in range(n) if (q | m) >> i & 1))
            if check_sha(answer2, data2):
                store(31, answer1, answer2)


def record_32():
    """Record 32: Glass Orchard: False Plates and Residue Chronicle."""
    data1, data2 = load_files(32)
    card = [v for k, v in data1.items() if "base64" not in v]

    def bmp(b):
        r = base64.b64decode(b)
        o = int.from_bytes(r[10:14], "little")
        w = int.from_bytes(r[18:22], "little", signed=True)
        h = int.from_bytes(r[22:26], "little", signed=True)
        st = (w * 3 + 3) // 4 * 4
        a = np.array(
            [
                np.frombuffer(r[o + i * st : o + i * st + w * 3], np.uint8).reshape(
                    w, 3
                )
                for i in range(abs(h))
            ]
        )
        return a[::-1] if h > 0 else a

    fr = None
    for v in card:
        for k, x in v.items():
            if isinstance(x, list) and len(x) == 3 and isinstance(x[0], list):
                fr = x
        if fr is None:
            for k, x in v.items():
                if isinstance(x, dict):
                    fr = list(x.values())
    fr = card[0]["fiducial_bgr"]
    R = []
    for i in range(4):
        e = bmp(data1[f"plate-{i}-exposed.bmp"]["base64"])
        r = bmp(data1[f"plate-{i}-reference.bmp"]["base64"])
        H, W = r.shape[:2]
        pt = [
            [(int(x), int(y)) for y, x in np.argwhere((r == np.array(c)).all(2))]
            for c in fr
        ]
        X = (e ^ r) & 1
        for o in pt[0]:
            for a in pt[1]:
                for b in pt[2]:
                    u = (a[0] - o[0], a[1] - o[1])
                    v = (b[0] - o[0], b[1] - o[1])
                    if (
                        u[0] * v[0] + u[1] * v[1]
                        or abs(u[0]) + abs(u[1]) != abs(v[0]) + abs(v[1])
                        or (u[0] and u[1])
                    ):
                        continue
                    C = [
                        (x, y, o[0] + x * u[0] + y * v[0], o[1] + x * u[1] + y * v[1])
                        for y in range(1, 16)
                        for x in range(1, 16)
                    ]
                    if any((not (0 <= p < W and 0 <= q < H) for _, _, p, q in C)):
                        continue
                    for c in range(3):
                        s = "".join(
                            (str(X[q, p, (x + 2 * y + c) % 3]) for x, y, p, q in C)
                        )
                        f = int(s[:208], 2).to_bytes(26, "big")
                        if zlib.crc32(f[:22]) == int.from_bytes(f[22:], "big"):
                            R.append(f)
    crc = [x for v in card for k, x in v.items() if "crc" in k.lower()]
    answer1 = None
    P = defaultdict(list)
    for f in R:
        P[f[0]].append(f[2:22])
    for t in itertools.product(*[P[k] for k in range(3)]):
        if zlib.crc32(b"".join(t)) in crc:
            answer1 = b"".join(t).decode()
    Q = []
    cap = {r["channel"]: r["captured"] for r in data2["captures.json"]["records"]}
    for ch in data2["channel-calibration.json"]["channels"]:
        p = ch["modulus"]
        c = Counter()
        for (x, y), (u, w) in itertools.combinations(ch["test_vectors"], 2):
            if (x - u) % p:
                g = (y - w) * pow(x - u, -1, p) % p
                c[g, (y - g * x) % p] += 1
        (g, b), n = c.most_common(1)[0]
        assert n >= 50
        Q.append((ch["channel"], p, (cap[ch["channel"]] - b) * pow(g, -1, p) % p))
    while 1:
        S = random.sample(Q, 16)
        x = 0
        N = 1
        for _, p, v in S:
            x += N * ((v - x) * pow(N, -1, p) % p)
            N *= p
        if x < 2**150:
            bad = [c for c, p, v in Q if x % p != v]
            if len(bad) <= 5:
                break
    store(32, answer1, f"{x}|{join_values(sorted(bad))}")


def record_33():
    """Record 33: Reservoir Relay and Relative Datum."""
    data1, data2 = load_files(33)
    data1 = only_file(data1)
    n = data1["nodes"]
    g = [[] for _ in range(n)]
    E = []
    for i, a, b, c, w in data1["edges"]:
        g[a].append(len(E))
        E.append([b, c, w])
        g[b].append(len(E))
        E.append([a, 0, -w])
    F = 0
    cost = 0
    while F < data1["demand"]:
        D = [10**18] * n
        D[0] = 0
        pe = [None] * n
        ch = 1
        while ch:
            ch = 0
            for u in range(n):
                if D[u] < 10**18:
                    for e in g[u]:
                        if E[e][1] and D[u] + E[e][2] < D[E[e][0]]:
                            D[E[e][0]] = D[u] + E[e][2]
                            pe[E[e][0]] = e
                            ch = 1
        v = n - 1
        f = data1["demand"] - F
        while v:
            f = min(f, E[pe[v]][1])
            v = E[pe[v] ^ 1][0]
        v = n - 1
        while v:
            E[pe[v]][1] -= f
            E[pe[v] ^ 1][1] += f
            v = E[pe[v] ^ 1][0]
        F += f
        cost += f * D[n - 1]
    answer1 = f"{cost}|" + join_values(
        sorted(
            (
                f"{r[0]}:{E[2 * k + 1][1]}"
                for k, r in enumerate(data1["edges"])
                if E[2 * k + 1][1]
            )
        )
    )
    C = data2["relative-control.json"]
    R = data2["beacon-ranges.json"]
    T = {"F0": [(0, 1, 0), (1, 1, 0), (2, 1, 0)]}
    ap = lambda f, l: [k * l[j] + o for j, k, o in T[f]]
    while len(T) < 5:
        for t in C["frames"]:
            if t in T:
                continue
            P = []
            for q in C["ties"]:
                if q["a"] == t and q["b"] in T:
                    P.append((q["a_local"], ap(q["b"], q["b_local"])))
                if q["b"] == t and q["a"] in T:
                    P.append((q["b_local"], ap(q["a"], q["a_local"])))
            if not P:
                continue
            m = [
                max(
                    (
                        (c, j, s * z, o)
                        for j in range(3)
                        for s in (1, -1)
                        for z in C["scales"]
                        for o, c in [
                            Counter((G[i] - s * z * l[j] for l, G in P)).most_common(1)[
                                0
                            ]
                        ]
                    )
                )
                for i in range(3)
            ]
            T[t] = [x[1:] for x in m]
    bt = sorted(
        (
            q["id"]
            for q in C["ties"]
            if ap(q["a"], q["a_local"]) != ap(q["b"], q["b_local"])
        )
    )
    S = [
        (s["id"], ap(s["frame"], s["local"]), s["squared_range"]) for s in R["stations"]
    ]
    found = {}
    for _ in range(20000):
        q = random.sample(S, 4)
        s0, r0 = (q[0][1], q[0][2])
        M = np.array([[2 * (a - b) for a, b in zip(s[1], s0)] for s in q[1:]], float)
        v = np.array(
            [
                sum((a * a for a in s[1])) - sum((b * b for b in s0)) - s[2] + r0
                for s in q[1:]
            ],
            float,
        )
        if abs(np.linalg.det(M)) < 1:
            continue
        x = tuple((int(round(a)) for a in np.linalg.solve(M, v)))
        if x in found:
            continue
        k = [s[0] for s in S if sum(((a - b) ** 2 for a, b in zip(x, s[1]))) == s[2]]
        if len(k) >= 5:
            found[x] = k
    c = []
    x = max(found, key=lambda k: len(found[k]))
    al = {s[0] for s in S}
    b1 = sorted(al - set(found[x]))
    b2 = sorted(al - set().union(*found.values()))
    pick_by_next_record(
        33,
        [
            (answer1, f"{join_values(x)}|{join_values(bt)}|{join_values(b)}")
            for b in (b1, b2)
        ],
    )


def record_34():
    """Record 34: Polyform Foundry and Copper Ledger: Split Settlement."""
    data1, data2 = load_files(34)
    data1 = only_file(data1)
    W, H = (data1["width"], data1["height"])
    hol = set(map(tuple, data1["holes"]))
    cells = [(x, y) for y in range(H) for x in range(W) if (x, y) not in hol]
    ix = {c: i for i, c in enumerate(cells)}
    pl = {}
    for k, c in data1["pieces"].items():
        s = set()
        for f in range(8):
            t = c
            if f & 4:
                t = [(-x, y) for x, y in t]
            for _ in range(f & 3):
                t = [(-y, x) for x, y in t]
            for x0 in range(-9, 18):
                for y0 in range(-9, 18):
                    u = frozenset(((x + x0, y + y0) for x, y in t))
                    if all((q in ix for q in u)) and tuple(data1["anchors"][k]) in u:
                        s.add(u)
        pl[k] = s
    sol = []

    def go(free, left, ac):
        if not left:
            if not free:
                sol.append(dict(ac))
            return
        best = None
        for k in left:
            o = [u for u in pl[k] if u <= free]
            if best is None or len(o) < len(best[1]):
                best = (k, o)
            if not o:
                return
        k, o = best
        for u in o:
            ac[k] = u
            go(free - u, left - {k}, ac)
            del ac[k]

    go(frozenset(cells), frozenset(pl), {})
    answer1 = "|".join(
        (
            f"{k}:"
            + join_values(
                (f"{x}.{y}" for x, y in sorted(v, key=lambda c: (c[1], c[0])))
            )
            for k, v in sorted(sol[0].items())
        )
    )
    bal = data2["balances.json"]
    C = data2["clearing.json"]
    M = data2["merchant.json"]
    off = {
        t: Counter(
            (
                c["raw"] - c["trusted"]
                for c in C["clock_calibration"]
                if c["terminal"] == t
            )
        ).most_common(1)[0]
        for t in {c["terminal"] for c in C["clock_calibration"]}
    }

    def dd(l):
        r = {}
        for e in l:
            assert r.setdefault(e["id"], e) == e
        return list(r.values())

    ev = dd(M["events"])
    rf = dd(M["refunds"])
    cr = dd(C["credits"])

    def conv(m, r):
        n, d = C["rates"][r]
        return (2 * n * m + d) // (2 * d)

    G = defaultdict(lambda: ([], []))
    for e in ev:
        G[e["terminal"], e["auth"], e["rate"], conv(e["minor"], e["rate"])][0].append(
            (e["time"], e["id"], e)
        )
    for c in cr:
        G[c["terminal"], c["auth"], c["rate"], c["settled_minor"]][1].append(
            (c["raw_time"] - off[c["terminal"]][0], c["id"], c)
        )
    bl = dict(bal["opening"])
    dst = {}
    E = {e["id"]: e for e in ev}
    multi = 0
    for k, (a, b) in G.items():
        a.sort(key=lambda t: t[:2])
        b.sort(key=lambda t: t[:2])
        assert len(a) == len(b), k
        multi += len(a) > 1
        for (t, _, e), (u, _, c) in zip(a, b):
            assert u - t in (0, 1), (k, t, u)
            bl[e["source"]] -= e["minor"]
            bl[c["destination"]] += c["settled_minor"]
            dst[e["id"]] = c["destination"]
    for r in rf:
        e = E[r["payment"]]
        bl[e["source"]] += r["minor"]
        bl[dst[e["id"]]] -= conv(r["minor"], e["rate"])
    d = [(k, v - bl[k]) for k, v in sorted(bal["reported_close"].items()) if v != bl[k]]
    answer2 = join_values((f"{k}:{v}" for k, v in d))
    store(34, answer1, answer2)


def record_35():
    """Record 35: Adjacent Powers and Broken Telegraph: Lost Codebook."""
    data1, data2 = map(only_file, load_files(35))
    inv = {c: b for a, b, c in data1["probes"]}
    answer1 = join_values((inv[t] for t in data1["target"]))
    check_sha(answer1, data1)
    b = data2["transmitted_bits"]
    n = len(b)
    L = data2["lanes"]
    pos = [i for l in range(L) for i in range(l, n, L)]
    miss = sorted((k for k, v in data2["partial_lengths"].items() if v is None))
    W = [
        [(s, l) for l in data2["burst_lengths"] for s in range(w[0], w[1] - l + 1)]
        for w in data2["burst_windows"]
    ]
    sols = set()
    for pm in set(itertools.permutations(data2["erased_length_multiset"])):
        ln = {**data2["partial_lengths"], **dict(zip(miss, pm))}
        c = 0
        p = 0
        T = {}
        for l, ch in sorted(((v, k) for k, v in ln.items())):
            c <<= l - p
            T[format(c, f"0{l}b")] = ch
            c += 1
            p = l
        for x in W[0]:
            for y in W[1]:
                t = list(b)
                for s, l in (x, y):
                    for i in range(s, s + l):
                        t[i] = "1" if t[i] == "0" else "0"
                o = [""] * n
                for i, q in enumerate(pos):
                    o[q] = t[i]
                r = ""
                w = ""
                for ch in o:
                    w += ch
                    if w in T:
                        r += T[w]
                        w = ""
                if (
                    not w
                    and len(r) == data2["plaintext_length"]
                    and (zlib.crc32(r.encode()) == data2["crc32"])
                ):
                    sols.add(
                        f"{r}|{x[0]}:{x[1]},{y[0]}:{y[1]}|"
                        + join_values((f"{k}:{ln[k]}" for k in miss))
                    )
    store(35, answer1, sols.pop())


def record_36():
    """Record 36: Root Register and Serpentine Film."""
    data1, data2 = map(only_file, load_files(36))
    p = data1["p"]
    c = data1["coefficients"]
    answer1 = join_values((x for x in range(p) if poly_eval(c, x, p) == 0))
    check_sha(answer1, data1)
    for m in (17, 0):
        g = {}
        for y, px, k in data2["rows"]:
            px = [v ^ k ^ m for v in px]
            g[y] = px[::-1] if y % 2 else px
        f = sum((g[y] for y in sorted(g)), [])
        answer2 = "".join((data2["alphabet"][f[i] % 32] for i in data2["indices"]))
        if check_sha(answer2, data2):
            store(36, answer1, answer2)
            break


def record_37():
    """Record 37: Binary Lattice and Black Pendulum: Phantom Clock."""
    data1, data2 = map(only_file, load_files(37))
    w = 20
    T = data1["traces"]
    par = lambda v: bin(v).count("1") & 1

    def g2(R, n):
        R = R[:]
        k = 0
        for q in range(n):
            i = next((i for i in range(k, len(R)) if R[i] >> q & 1), None)
            if i is None:
                return None
            R[k], R[i] = (R[i], R[k])
            for j in range(len(R)):
                if j != k and R[j] >> q & 1:
                    R[j] ^= R[k]
            k += 1
        return sum(((R[i] >> n & 1) << i for i in range(n)))

    m = []
    for o in range(w):
        while 1:
            S = random.sample(T, 24)
            c = g2([x | 1 << w | (y >> o & 1) << w + 1 for x, y in S], w + 1)
            if (
                c is not None
                and sum((par((x | 1 << w) & c) != y >> o & 1 for x, y in T)) <= 9
            ):
                break
        m.append(c)
    M = (1 << w) - 1
    answer1 = join_values(
        (
            format(
                g2([m[o] & M | (y >> o & 1 ^ m[o] >> w) << w for o in range(w)], w),
                "05x",
            )
            for y in data1["capture"]
        )
    )
    r = data2["readings"]
    n = len(data2["impulses"])
    r = sorted(((q["tick"], q["sensor"]) for q in r))
    o = run_c(
        PENDULUM_C,
        f"{n} {len(r)} {data2['final_position']} "
        + join_values(data2["impulses"], " ")
        + " "
        + join_values((join_values(q, " ") for q in r), " "),
    )
    s = set(o.split())
    store(37, answer1, s.pop())


def record_38():
    """Record 38: Integer Lifts and Exponent Ledger."""
    data1, data2 = map(only_file, load_files(38))
    c = list(map(int, data1["terminal"]))
    for i, j, k in reversed(data1["operations"]):
        c[i] -= k * c[j] ** 2
    answer1 = join_values(c)
    check_sha(answer1, data1)
    p = data2["p"]
    e = [
        next((k for k in range(1, 65536, 2) if pow(g, k, p) == h))
        for g, h in data2["calibration"]
    ]
    answer2 = "".join(
        (
            chr(pow(t, pow(e[j % 8], -1, 65536), p))
            for j, t in enumerate(data2["target"])
        )
    )
    check_sha(answer2, data2)
    store(38, answer1, answer2)


def record_39():
    """Record 39: Trellis Echo and Ivory Mosaic: Missing Runs."""
    data1, data2 = load_files(39)
    data2 = only_file(data2)
    C = data1["capture.json"]
    K = data1["known-experiments.json"]
    par = [bin(i).count("1") & 1 for i in range(32)]
    m = []
    for ch in range(3):
        st = Counter()
        for t in K["training"]:
            h = 0
            for i, b in enumerate(t["input"]):
                x = h << 1 | int(b)
                h = x & 15
                st[x, int(t["output"][3 * i + ch])] += 1
        r = sorted(
            (
                (sum((c for (x, o), c in st.items() if par[x & k] ^ p != o)), k, p)
                for k in range(1, 32)
                for p in (0, 1)
            )
        )
        m.append(r[0][1:])
    e = C["encoded"]
    D = {0: (0, "")}
    for i in range(0, len(e), 3):
        N = {}
        for h, (c, s) in D.items():
            for b in (0, 1) if i // 3 < C["payload_bytes"] * 8 else (0,):
                x = h << 1 | b
                d = c + sum(
                    (par[x & k] ^ p != int(e[i + j]) for j, (k, p) in enumerate(m))
                )
                q = x & 15
                if q not in N or d < N[q][0]:
                    N[q] = (d, s + str(b))
        D = N
    c, s = D[0]
    f = int(s[:-4], 2).to_bytes(C["payload_bytes"], "big")
    answer1 = (
        f[:-4].decode()
        + "|"
        + join_values((k for k, _ in m))
        + "|"
        + join_values((p for _, p in m), "")
    )
    n = data2["size"]

    def pats(runs):
        out = []

        def go(i, p, v):
            if i == len(runs):
                out.append(v)
                return
            rest = sum(runs[i + 1 :]) + len(runs) - i - 1
            for s in range(p, n - rest - runs[i] + 1):
                go(i + 1, s + runs[i] + 1, v | (1 << runs[i]) - 1 << s)

        go(0, 0, 0)
        return out

    def line(l):
        r = l["runs"]
        z = [i for i, v in enumerate(r) if v is None]
        t = l["total"] - sum((v or 0 for v in r))
        o = []
        if not z:
            assert t == 0
            return np.unique(np.array(pats(r)))
        for c in itertools.product(range(1, t + 1), repeat=len(z)):
            if sum(c) == t:
                q = r[:]
                for i, v in zip(z, c):
                    q[i] = v
                o += pats(q)
        return np.unique(np.array(o))

    R = [line(l) for l in data2["rows"]]
    Q = [line(l) for l in data2["columns"]]
    FU = (1 << n) - 1
    h = n // 2
    quad = data2["quadrants"]
    sols = []

    def prop(R, Q):
        R = R[:]
        Q = Q[:]
        prev = None
        while 1:
            r1 = [int(np.bitwise_and.reduce(x)) for x in R]
            r0 = [int(np.bitwise_or.reduce(x)) for x in R]
            for c in range(n):
                a = sum(((r1[r] >> c & 1) << r for r in range(n)))
                o = sum(((r0[r] >> c & 1) << r for r in range(n)))
                Q[c] = Q[c][(Q[c] & a == a) & (Q[c] & ~o == 0)]
                if not len(Q[c]):
                    return None
            c1 = [int(np.bitwise_and.reduce(x)) for x in Q]
            c0 = [int(np.bitwise_or.reduce(x)) for x in Q]
            for r in range(n):
                a = sum(((c1[c] >> r & 1) << c for c in range(n)))
                o = sum(((c0[c] >> r & 1) << c for c in range(n)))
                R[r] = R[r][(R[r] & a == a) & (R[r] & ~o == 0)]
                if not len(R[r]):
                    return None
            k = (sum(map(len, R)), sum(map(len, Q)))
            if k == prev:
                break
            prev = k
        r1 = [int(np.bitwise_and.reduce(x)) for x in R]
        r0 = [int(np.bitwise_or.reduce(x)) for x in R]
        pc = lambda v: bin(v).count("1")
        lo = (1 << h) - 1
        for i, (rs, mk) in enumerate(
            [
                (range(h), lo),
                (range(h), FU ^ lo),
                (range(h, n), lo),
                (range(h, n), FU ^ lo),
            ]
        ):
            if (
                not sum((pc(r1[r] & mk) for r in rs))
                <= quad[i]
                <= sum((pc(r0[r] & mk) for r in rs))
            ):
                return None
        for i, f in enumerate((lambda r: r, lambda r: n - 1 - r)):
            if (
                not sum((r1[r] >> f(r) & 1 for r in range(n)))
                <= data2["diagonals"][i]
                <= sum((r0[r] >> f(r) & 1 for r in range(n)))
            ):
                return None
        return (R, Q)

    def go(R, Q):
        pass
        z = prop(R, Q)
        if z is None:
            return
        R, Q = z
        o = [(len(x), 0, i) for i, x in enumerate(R) if len(x) > 1] + [
            (len(x), 1, i) for i, x in enumerate(Q) if len(x) > 1
        ]
        if not o:
            sols.append([int(x[0]) for x in R])
            return
        _, k, i = min(o)
        for v in (R, Q)[k][i]:
            a, b = (R[:], Q[:])
            (a, b)[k][i] = np.array([v])
            go(a, b)

    go(R, Q)
    answer2 = "".join((str(v >> c & 1) for v in sols[0] for c in range(n)))
    store(39, answer1, answer2)


def record_40():
    """Record 40: Cipher Cages and Twofold Inventory."""
    data1, data2 = map(only_file, load_files(40))
    cg = [None] * 64
    for i, c in enumerate(data1["cages"]):
        for x in c["cells"]:
            cg[x] = i
    len(data1["cages"])
    g = [0] * 64
    row = [0] * 8
    col = [0] * 8
    S = [c["sum"] for c in data1["cages"]]
    K = [len(c["cells"]) for c in data1["cages"]]
    sol = []

    def put(i, d, s):
        g[i] = d if s else 0
        row[i // 8] ^= 1 << d
        col[i % 8] ^= 1 << d
        if cg[i] is not None:
            S[cg[i]] -= d if s else -d
            K[cg[i]] -= 1 if s else -1

    for i, d in data1["givens"]:
        put(i, d, 1)

    def cand(i):
        u = row[i // 8] | col[i % 8]
        r = []
        for d in range(1, 9):
            if u >> d & 1:
                continue
            if cg[i] is not None:
                s = S[cg[i]] - d
                k = K[cg[i]] - 1
                if not k <= s <= 8 * k:
                    continue
            r.append(d)
        return r

    def go():
        b = None
        for i in range(64):
            if not g[i]:
                c = cand(i)
                if b is None or len(c) < len(b[1]):
                    b = (i, c)
                if not c:
                    return
        if b is None:
            sol.append(join_values(g, ""))
            return
        for d in b[1]:
            put(b[0], d, 1)
            go()
            put(b[0], d, 0)

    go()
    answer1 = sol[0]
    I = data2["items"]
    n = len(I)

    def half(l):
        r = [(0, 0, 0, 0)]
        for i in l:
            w = I[i]
            r += [
                (m + w["mass"], f + w["flux"], c + (1 << 6 * w["class"]), k | 1 << i)
                for m, f, c, k in r
            ]
        return r

    T = sum((v << 6 * i for i, v in enumerate(data2["class_counts"])))
    D = defaultdict(list)
    for m, f, c, k in half(range(n // 2)):
        D[m, f].append((c, k))
    r = []
    for m, f, c, k in half(range(n // 2, n)):
        for c2, k2 in D.get((data2["total_mass"] - m, data2["total_flux"] - f), []):
            if c + c2 == T:
                r.append(
                    join_values(
                        sorted((I[i]["id"] for i in range(n) if (k | k2) >> i & 1))
                    )
                )
    store(40, answer1, r[0])


def record_41():
    """Record 41: Scarred Inscription and Rotated Bit Bus."""
    data1, data2 = map(only_file, load_files(41))
    al = data1["alphabet"]
    L = data1["original_length"]

    def ed(a, b):
        p = list(range(len(b) + 1))
        for i, x in enumerate(a):
            q = [i + 1]
            for j, y in enumerate(b):
                q.append(min(p[j + 1] + 1, q[j] + 1, p[j] + (x != y)))
            p = q
        return p[-1]

    o = {}
    for r in data1["records"]:
        f = set()
        c = max(r["copies"], key=len)
        base = (
            {c[:i] + c[i + 1 :] for i in range(len(c))}
            if len(c) == L + 1
            else {c[:i] + x + c[i:] for i in range(len(c) + 1) for x in al}
        )
        for b in base:
            for i in range(L):
                for x in al:
                    s = b[:i] + x + b[i + 1 :]
                    if zlib.crc32(s.encode()) == r["crc32"] and all(
                        (ed(s, k) <= 2 for k in r["copies"])
                    ):
                        f.add(s)
        assert len(f) == 1, (r["index"], f)
        o[r["index"]] = f.pop()
    answer1 = "".join((o[i] for i in sorted(o)))
    m = fit_lanes(data2["probes"], 32, 32)
    answer2 = b"".join(
        (undo_lanes(v, m).to_bytes(4, "little") for v in data2["target"])
    ).decode("latin1")
    check_sha(answer2, data2)
    store(41, answer1, answer2)


def record_42():
    """Record 42: Triangular Function and Nonlinear Parity."""
    data1, data2 = map(only_file, load_files(42))
    w = data1["width"]
    P = data1["probes"]
    n = len(P)
    X = [sum(((x >> i & 1) << k for k, (x, _) in enumerate(P))) for i in range(w)]
    Y = [sum(((y >> i & 1) << k for k, (_, y) in enumerate(P))) for i in range(w)]
    basis = []

    def red(v, c=0):
        for b, q in basis:
            if v >> b.bit_length() - 1 & 1:
                v ^= b
                c ^= q
        return (v, c)

    def add(v, c):
        v, c = red(v, c)
        assert v
        basis.append((v, c))

    add((1 << n) - 1, 1 << w)
    F = []
    for i in range(w):
        t, c = red(Y[i] ^ X[i])
        f = []
        if i < 2:
            assert t == 0
            f = [(c, None)]
        else:
            for j, k in itertools.combinations(range(i), 2):
                u, d = red(X[j] & X[k])
                if u == t:
                    f.append((c ^ d, (j, k)))
        assert len(f) == 1, (i, len(f))
        F.append(f[0])
        add(X[i], 1 << i)
    pc = lambda v: bin(v).count("1") & 1

    def inv(y):
        x = 0
        for i, (c, q) in enumerate(F):
            b = y >> i & 1 ^ pc(c & (x | 1 << w))
            if q:
                b ^= x >> q[0] & x >> q[1] & 1
            x |= b << i
        return x

    answer1 = (
        b"".join((inv(t).to_bytes(3, "little") for t in data1["target"]))
        .rstrip(b"\x00")
        .decode("latin1")
    )
    check_sha(answer1, data1)
    mon = [()] + [(i,) for i in range(8)] + list(itertools.combinations(range(8), 2))
    N = len(mon)
    ph = [
        sum((all((x >> i & 1 for i in m)) << k for k, m in enumerate(mon)))
        for x in range(256)
    ]
    E = data2["examples"]
    S = [0] * 256
    for o in range(8):
        best = (99,)
        for _ in range(4000):
            T = random.sample(E, 60)
            k = 0
            M = []
            for x, y in T:
                v = ph[x] | (y >> o & 1) << N
                for b in M:
                    if v >> (b & (1 << N) - 1).bit_length() - 1 & 1:
                        v ^= b
                if v & (1 << N) - 1:
                    M.append(v)
                if len(M) == N:
                    break
            if len(M) < N:
                continue
            M.sort(key=lambda v: (v & (1 << N) - 1).bit_length())
            c = 0
            for b in M:
                q = (b & (1 << N) - 1).bit_length() - 1
                c |= (b >> N ^ pc(b & c & (1 << q) - 1)) << q
            e = sum((pc(ph[x] & c) != y >> o & 1 for x, y in E))
            if e < best[0]:
                best = (e, c)
        for x in range(256):
            S[x] |= pc(ph[x] & best[1]) << o
    m = bytes((S.index(c) for c in data2["ciphertext"]))
    store(42, answer1, m.decode() + "|" + bytes(S).hex())


def record_43():
    """Record 43: Parity Cathedral: Twin Choirs and Blackout Timetable."""
    data1, data2 = load_files(43)
    data1 = only_file(data1)
    p = data1["modulus"]
    d = data1["degree_each"]
    R = [(r["x"], r.get("unordered_pair")) for r in data1["rows"]]
    R = [(x, q) for x, q in R if q and None not in q]
    rows = [(x, sum(q) % p, q[0] * q[1] % p) for x, q in R]
    while 1:
        s = solve_mod(
            [
                [pow(x, i, p) for i in range(d + 1)] + [y]
                for x, y, _ in random.sample(rows, d + 1)
            ],
            p,
        )
        if s and sum((poly_eval(s, x, p) != y for x, y, _ in rows)) <= 9:
            break
    bad = sorted((x for x, y, _ in rows if poly_eval(s, x, p) != y))
    gdr = [r for r in rows if r[0] not in bad]
    m = 2 * d + 1
    q = solve_mod([[pow(x, i, p) for i in range(m)] + [z] for x, _, z in gdr[:m]], p)
    assert all((poly_eval(q, x, p) == z for x, _, z in gdr))
    D = [
        (sum((s[i] * s[k - i] for i in range(d + 1) if 0 <= k - i <= d)) - 4 * q[k]) % p
        for k in range(m)
    ]
    lead = next((r for r in range(1, p) if r * r % p == D[-1]))
    h = [0] * (d + 1)
    h[d] = lead
    iv = pow(2 * lead, -1, p)
    for k in range(d - 1, -1, -1):
        t = sum((h[i] * h[d + k - i] for i in range(k + 1, d) if k < d + k - i <= d))
        h[k] = (D[d + k] - t) * iv % p
    i2 = pow(2, -1, p)
    u, v = sorted(
        [
            [(a + e) * i2 % p for a, e in zip(s, h)],
            [(a - e) * i2 % p for a, e in zip(s, h)],
        ]
    )
    assert all(
        (
            {poly_eval(u, x, p), poly_eval(v, x, p)} == set(z)
            for x, z in R
            if x not in bad
        )
    )
    answer1 = f"{join_values(u)}|{join_values(v)}|{join_values(bad)}"
    G = {}
    gs = data2["gate-experiments.json"]
    for g in gs["gates"]:
        c = sorted(
            (
                (
                    sum((int((t - a) % P < s) != o for t, o in g["observations"])),
                    P,
                    a,
                    s,
                )
                for P in range(gs["period_range"][0], gs["period_range"][1] + 1)
                for a in range(P)
                for s in range(1, P)
            )
        )
        G[g["gate"]] = c[0][1:]
    N = data2["network.json"]
    V = N["nodes"]
    end = V[-1]
    cps = N["checkpoints"]
    out = defaultdict(list)
    for e in N["edges"]:
        out[e[1]].append(e)

    def lb(ix):
        L = {n: 10**9 for n in V}
        L[end] = 0
        for _ in V:
            for e in N["edges"]:
                L[e[1]] = min(L[e[1]], L[e[2]] + e[ix])
        return L

    LT, LE, LR, LC = (lb(4), lb(5), lb(6), lb(3))
    cols = sorted({e[7] for e in N["edges"]})

    def run(first_is_listed, stop_end):
        lay = [dict() for _ in range(N["deadline"] + 1)]
        lay[0][V[0], 0, 0, 0, -1, 0, 0] = (0, (V[0],), "")
        best = None
        for t in range(N["deadline"] + 1):
            for (n, E, K, cm, lc, ck, vs), (toll, seq, vid) in lay[t].items():
                if n == end and cm == (1 << len(cols)) - 1 and (ck == 3) and (vs == 2):
                    z = (toll, t, seq, vid)
                    if best is None or z < best:
                        best = z
                if n == end and stop_end:
                    continue
                for e in out[n]:
                    P, a, s = G[e[8]]
                    q = t
                    while (q - a) % P >= s:
                        q += 1
                    t2 = q + e[4]
                    E2 = E + e[5]
                    K2 = K + e[6]
                    w = e[2]
                    if (
                        t2 + LT[w] > N["deadline"]
                        or E2 + LE[w] > N["energy"]
                        or K2 + LR[w] > N["risk"]
                    ):
                        continue
                    c = toll + e[3] + (N["change_fee"] if lc not in (-1, e[7]) else 0)
                    if (
                        best
                        and c + LC[w] - N["permit_discount"] - N["change_fee"] > best[0]
                    ):
                        continue
                    ck2 = ck | (1 << cps.index(w) if w in cps else 0)
                    gr = (
                        ck2 & 1 and (not ck & 1) if first_is_listed else ck == 0 and ck2
                    )
                    opts = [(vs, c, vid)]
                    if vs == 1 and e[7] == N["permit_color"]:
                        opts.append(
                            (2, c - e[3] + max(0, e[3] - N["permit_discount"]), e[0])
                        )
                    for v, cc, vi in opts:
                        if gr and v == 0:
                            v = 1
                        k = (w, E2, K2, cm | 1 << cols.index(e[7]), e[7], ck2, v)
                        z = (cc, seq + (w,), vi)
                        if k not in lay[t2] or z < lay[t2][k]:
                            lay[t2][k] = z
            lay[t] = None
        return best

    sch = ";".join((f"{g}:{join_values(v)}" for g, v in sorted(G.items())))
    c = []
    for f in (True, False):
        b = run(f, True)
        if b:
            c.append((answer1, f"{sch}|{'>'.join(b[2])}|{b[3]}|{b[0]}|{b[1]}"))
    pick_by_next_record(43, c)


def record_44():
    """Record 44: Latent Channel and Hidden Dendrite."""
    data1, data2 = map(only_file, load_files(44))
    T, E, O = (data1["transition_cost"], data1["emission_cost"], data1["observations"])
    n = len(O)
    S = range(8)
    C = [[10**9] * 8 for _ in range(n)]
    C[-1][data1["terminal"]] = E[data1["terminal"]][O[-1]]
    for i in range(n - 2, -1, -1):
        for s in S:
            C[i][s] = E[s][O[i]] + min((T[s][q] + C[i + 1][q] for q in S))
    p = data1["start"]
    v = min((T[p][q] + C[0][q] for q in S))
    r = ""
    for i in range(n):
        m = min((T[p][q] + C[i][q] for q in S))
        p = next((q for q in S if T[p][q] + C[i][q] == m))
        r += data1["states"][p]
    answer1 = f"{v}|{r}"
    D = defaultdict(Counter)
    for a, b, h in data2["replicates"]:
        D[tuple(sorted((a, b)))][h] += 1
    H = {k: c.most_common(1)[0] for k, c in D.items()}
    cl = {l: frozenset([l]) for l in data2["leaves"]}
    o = []
    for h in sorted({h for h, _ in H.values()}):
        s = set()
        for (a, b), (x, _) in H.items():
            if x == h:
                s |= {cl[a], cl[b]}
        assert len(s) == 2
        u = frozenset().union(*s)
        for l in u:
            cl[l] = u
        o.append(f"{h}:{join_values(sorted(u))}")
    answer2 = ";".join(o)
    store(44, answer1, answer2)


def record_45():
    """Record 45: Resonance Kernel and Projection Calc."""
    data1, data2 = load_files(45)
    data2 = only_file(data2)
    K = data1["impulse-calibration.json"]
    R = data1["shuffled-ring.json"]
    p = 1000003
    T = K["trials"]
    answer1 = None
    while 1:
        c = solve_mod(
            [
                [v % p for v in x[1:]] + [1, (y - x[0]) % p]
                for x, y in random.sample(T, 9)
            ],
            p,
        )
        if c:
            c = [1] + [v - p if v > p // 2 else v for v in c]
            if (
                max(map(abs, c[:9])) <= 3
                and sum((sum((a * b for a, b in zip(c, x + [1]))) != y for x, y in T))
                <= 9
            ):
                break
    S = R["samples"]
    n = len(S)
    for r in range(n):
        h = R["history_oldest_first"][:]
        for y in S[r:] + S[:r]:
            v = y - c[9] - sum((c[i] * h[-i] for i in range(1, 9)))
            if not 0 <= v < 128:
                break
            h.append(v)
        else:
            m = bytes(h[8:])
            if zlib.crc32(m) == R["message_crc32"]:
                answer1 = m.decode() + "|" + join_values(c)
    W, H = (data2["width"], data2["height"])
    tr = []
    for r in range(H):
        tr.append([int(i // W == r) for i in range(W * H)] + [data2["row_totals"][r]])
    for q in range(W - 1):
        tr.append([int(i % W == q) for i in range(W * H)] + [data2["column_totals"][q]])
    M = data2["measurements"]
    sols = set()

    def msolve_f(M):
        return solve_mod([[v % p for v in r] for r in M], p)

    while not sols:
        c = msolve_f(tr + [m["mask"] + [m["reading"]] for m in random.sample(M, 27)])
        if c is None or max(c) > 3:
            continue
        bad = [
            m["id"]
            for m in M
            if sum((a * b for a, b in zip(m["mask"], c))) != m["reading"]
        ]
        if len(bad) <= data2["faults"]:
            sols.add(join_values(c, "") + "|" + join_values(sorted(bad)))
    store(45, answer1, sols.pop())


def record_46():
    """Record 46: Single-Pass Itinerary and Archive of Echoes: Broken Directory."""
    data1, data2 = load_files(46)
    data1 = only_file(data1)
    C = data1["costs"]
    n = len(C)
    pre = [0] * n
    for a, b in data1["precedence"]:
        pre[b] |= 1 << a
    FU = (1 << n) - 1
    [{} for _ in range(n)]
    cur = {(1, 0): (0, (0,))}
    for _ in range(n - 1):
        N = {}
        for (m, u), (c, s) in cur.items():
            for v in range(n):
                if (
                    m >> v & 1
                    or C[u][v] is None
                    or pre[v] & ~m
                    or (v == n - 1 and m | 1 << v != FU)
                ):
                    continue
                k = (m | 1 << v, v)
                z = (c + C[u][v], s + (v,))
                if k not in N or z < N[k]:
                    N[k] = z
        cur = N
    c, s = cur[FU, n - 1]
    answer1 = f"{c}|{join_values(s)}"
    card = data2["directory-card.json"]
    bl = defaultdict(set)
    cnt = 0
    for k, v in data2.items():
        if not k.startswith("frag"):
            continue
        r = base64.b64decode(v["base64"])
        for rev in "AB":
            if rev == "A":
                pt, o, ln, crc = (
                    r[0],
                    r[1],
                    int.from_bytes(r[2:4], "little"),
                    int.from_bytes(r[4:8], "little"),
                )
            else:
                crc, o, pt, ln = (
                    int.from_bytes(r[:4], "big"),
                    r[4],
                    r[5],
                    int.from_bytes(r[6:8], "big"),
                )
            p = r[8:]
            if ln != len(p) or ln % 2:
                continue
            w = (pt ^ o * 29) & 255
            p = bytes((x ^ w for x in p))
            d = b""
            for i in range(0, ln, 2):
                c, x = (p[i], p[i + 1]) if rev == "A" else (p[i + 1], p[i])
                if not c:
                    break
                d += bytes([x]) * c
            else:
                q = 0
                t = []
                for x in d:
                    q ^= x
                    t.append(q)
                t = bytes(t)
                if zlib.crc32(t) == crc:
                    bl[o, pt].add((t, crc))
                    cnt += 1
    n = card["blocks"]
    answer2 = None

    def go(i, tag, ac):
        nonlocal answer2
        if answer2:
            return
        if i == n:
            if ac[-1][1] == card["terminal_crc32"]:
                f = b"".join((t for t, _ in ac))
                if hashlib.sha256(f).hexdigest() == card["archive_sha256"]:
                    answer2 = f.decode()
            return
        for z in bl.get((i % 8, tag), ()):
            if z not in ac:
                go(i + 1, z[1] & 255, ac + [z])

    go(0, 0, [])
    store(46, answer1, answer2)


def record_47():
    """Record 47: Circular Multiplication and Ghost Instrument: Coupled Sensors."""
    data1, data2 = load_files(47)
    data1 = only_file(data1)
    p = 257
    n = 17
    circ = lambda x: [[x[(o - i) % n] for i in range(n)] for o in range(n)]
    c = Counter()
    for x, y in data1["probes"]:
        k = solve_mod([r + [v] for r, v in zip(circ(x), y)], p)
        if k:
            c[tuple(k)] += 1
    k = c.most_common(1)[0][0]
    answer1 = (
        b"".join(
            (
                bytes(solve_mod([r + [v] for r, v in zip(circ(k), t)], p))
                for t in data1["target"]
            )
        )
        .rstrip(b"\x00")
        .decode("latin1")
    )
    check_sha(answer1, data1)
    K = data2["calibration.json"]
    RA = data2["instrument-a.json"]
    RB = data2["instrument-b.json"]
    FP = K["feature_pairs"]
    pm = [
        Counter(
            (j for f in FP for j in range(8) if f["canonical"][j] == f["sensor_b"][o])
        ).most_common(1)[0]
        for o in range(8)
    ]
    pm = [x for x, _ in pm]
    Q = K["quantum"]
    GB = [
        (g, b)
        for g in K["gain_options"]
        for b in range(K["bias_bounds"][0], K["bias_bounds"][1] + 1)
        if sum(
            (
                (g * c["level"] + b) // Q * Q != c["reading"]
                for c in K["gain_calibration"]
            )
        )
        <= K["gain_faults"]
    ]
    q = 1000003
    R = RA["rows"]
    M = {}
    for _ in range(20000):
        c = solve_mod(
            [
                [1] + [v % q for v in r["features"]] + [r["reading"] % q]
                for r in random.sample(R, 9)
            ],
            q,
        )
        if not c:
            continue
        c = tuple((v - q if v > q // 2 else v for v in c))
        if max(map(abs, c)) <= 27 and c not in M:
            M[c] = [
                r["id"]
                for r in R
                if c[0] + sum((a * b for a, b in zip(c[1:], r["features"])))
                != r["reading"]
            ]
        if len(M) >= 2 and sum((len(v) <= 30 for v in M.values())) >= 2:
            break
    cd = []
    for c, ba in M.items():
        for g, b in GB:
            bb = [
                r["id"]
                for r in RB["rows"]
                if (
                    g
                    * (c[0] + sum((c[1 + pm[o]] * r["features"][o] for o in range(8))))
                    + b
                )
                // Q
                * Q
                != r["reading"]
            ]
            if len(bb) < 60:
                pass
            if len(bb) == RB["bad_count"] and len(ba) == RA["bad_count"]:
                cd.append(
                    (
                        answer1,
                        f"{join_values(c)}|{join_values(pm)}|{g},{b}|{join_values(sorted(ba + bb))}",
                    )
                )
    pick_by_next_record(47, cd)


def record_48():
    """Record 48: Single-Pass Itinerary and Congruence Matrix."""
    data1, data2 = map(only_file, load_files(48))
    C = data1["costs"]
    n = len(C)
    pre = [0] * n
    for a, b in data1["precedence"]:
        pre[b] |= 1 << a
    FU = (1 << n) - 1
    [{} for _ in range(n)]
    cur = {(1, 0): (0, (0,))}
    for _ in range(n - 1):
        N = {}
        for (m, u), (c, s) in cur.items():
            for v in range(n):
                if (
                    m >> v & 1
                    or C[u][v] is None
                    or pre[v] & ~m
                    or (v == n - 1 and m | 1 << v != FU)
                ):
                    continue
                k = (m | 1 << v, v)
                z = (c + C[u][v], s + (v,))
                if k not in N or z < N[k]:
                    N[k] = z
        cur = N
    c, s = cur[FU, n - 1]
    answer1 = f"{c}|{join_values(s)}"
    x = [0] * 5
    N = 1
    for t in data2["tables"]:
        q = t["p"]
        best = {}
        for S in itertools.combinations(t["rows"], 5):
            c = solve_mod(S, q)
            if c and tuple(c) not in best:
                best[tuple(c)] = sum(
                    (
                        (sum((a * b for a, b in zip(c, r))) - r[5]) % q != 0
                        for r in t["rows"]
                    )
                )
        c = sorted(best, key=best.get)
        c = c[0]
        x = [v + N * ((w - v) * pow(N, -1, q) % q) for v, w in zip(x, c)]
        N *= q
    answer2 = join_values(x)
    check_sha(answer2, data2)
    store(48, answer1, answer2)


def record_49():
    """Record 49: Integer Lifts and Interaction Ghost."""
    data1, data2 = map(only_file, load_files(49))
    c = list(map(int, data1["terminal"]))
    for i, j, k in reversed(data1["operations"]):
        c[i] -= k * c[j] ** 2
    answer1 = join_values(c)
    check_sha(answer1, data1)
    a0 = answer1
    data1 = data2
    p = 1000003
    R = data1["rows"]
    b = data1["bound"]
    sols = set()

    def row(x, i, j):
        return [1] + x + [x[i] * x[j]]

    for it in range(400):
        for i, j in itertools.combinations(range(6), 2):
            S = random.sample(R, 8)
            c = solve_mod(
                [
                    [v % p for v in row(r["features"], i, j)] + [r["output"] % p]
                    for r in S
                ],
                p,
            )
            if not c:
                continue
            c = [v - p if v > p // 2 else v for v in c]
            if max(map(abs, c)) > b or c[-1] == 0:
                continue
            bad = sorted(
                (
                    r["id"]
                    for r in R
                    if sum((u * v for u, v in zip(c, row(r["features"], i, j))))
                    != r["output"]
                )
            )
            if len(bad) <= 14:
                sols.add(f"{i},{j}|{join_values(c)}|{join_values(bad)}")
    answer1 = sols.pop()
    store(49, a0, answer1)


def record_50():
    """Record 50: Halfword Machine and Phase Mesh."""
    X, data2 = map(only_file, load_files(50))
    H = X
    M = 65535

    def st(r, P, op, rev=0):
        r = r[:]
        for o, a, b in reversed(P) if rev else P:
            k = op[o]
            if k == 0:
                r[a] ^= b
            elif k == 1:
                r[a] = r[a] + (-b if rev else b) & M
            elif k == 2:
                s = (-b if rev else b) % 16
                r[a] = (r[a] << s | r[a] >> 16 - s) & M
            elif k == 3:
                r[a], r[b] = (r[b], r[a])
            elif k == 4:
                r[a] = r[a] + (-r[b] if rev else r[b]) & M
            elif k == 5:
                r[a] = r[a] * (pow(2 * b + 1, -1, 65536) if rev else 2 * b + 1) & M
            else:
                r[a] ^= r[b] & 65520
        return r

    ops = sorted({p[0] for p in H["program"]})
    for pm in itertools.permutations(range(7)):
        op = dict(zip(ops, pm))
        try:
            if all((st(x, P, op) == y for x, P, y in H["probes"])):
                i = st(H["terminal"], H["program"], op, 1)
                answer2 = join_values(i)
        except IndexError:
            pass
    p = data2["modulus"]
    N = data2["nodes"]
    d = {}
    for r in data2["readings"]:
        d[r["a"], r["b"]] = r["delta"]
        d[r["b"], r["a"]] = -r["delta"] % p
    r0, v0 = data2["anchor"]
    ph = {r0: v0}
    for n in N:
        if n != r0:
            c = Counter(((d[r0, k] + d[k, n]) % p for k in N if k not in (r0, n)))
            c[d[r0, n]] += 1
            ph[n] = (v0 + c.most_common(1)[0][0]) % p
    for _ in range(5):
        ph = {
            n: (
                v0
                if n == r0
                else Counter(((ph[k] + d[k, n]) % p for k in N if k != n)).most_common(
                    1
                )[0][0]
            )
            for n in N
        }
    bad = sorted(
        (
            r["id"]
            for r in data2["readings"]
            if (ph[r["b"]] - ph[r["a"]]) % p != r["delta"]
        )
    )
    a3 = join_values((ph[n] for n in N)) + "|" + join_values(bad)
    store(50, answer2, a3)


def record_51():
    """Record 51: Interference Spectrum and Glass Orchard: False Plates."""
    data1, data2 = load_files(51)
    data1 = only_file(data1)
    n = 21
    adj = defaultdict(set)
    for a, b in data1["edges"]:
        adj[a].add(b)
        adj[b].add(a)
    C = data1["costs"]
    lb = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        lb[i] = lb[i + 1] + min(C[i])
    best = [10**9, None]
    c = [None] * n

    def go(i, s):
        if s + lb[i] >= best[0]:
            return
        if i == n:
            best[0] = s
            best[1] = c[:]
            return
        for k in range(4):
            if all((c[j] != k for j in adj[i] if j < i)):
                c[i] = k
                go(i + 1, s + C[i][k])
                c[i] = None

    go(0, 0)
    a1_0 = f"{best[0]}|{join_values(best[1], '')}"
    data1 = data2
    data2 = None
    card = [v for k, v in data1.items() if "base64" not in v]

    def bmp(b):
        r = base64.b64decode(b)
        o = int.from_bytes(r[10:14], "little")
        w = int.from_bytes(r[18:22], "little", signed=True)
        h = int.from_bytes(r[22:26], "little", signed=True)
        st = (w * 3 + 3) // 4 * 4
        a = np.array(
            [
                np.frombuffer(r[o + i * st : o + i * st + w * 3], np.uint8).reshape(
                    w, 3
                )
                for i in range(abs(h))
            ]
        )
        return a[::-1] if h > 0 else a

    fr = None
    for v in card:
        for k, x in v.items():
            if isinstance(x, list) and len(x) == 3 and isinstance(x[0], list):
                fr = x
        if fr is None:
            for k, x in v.items():
                if isinstance(x, dict):
                    fr = list(x.values())
    fr = card[0]["fiducial_bgr"]
    R = []
    for i in range(4):
        e = bmp(data1[f"plate-{i}-exposed.bmp"]["base64"])
        r = bmp(data1[f"plate-{i}-reference.bmp"]["base64"])
        H, W = r.shape[:2]
        pt = [
            [(int(x), int(y)) for y, x in np.argwhere((r == np.array(c)).all(2))]
            for c in fr
        ]
        X = (e ^ r) & 1
        for o in pt[0]:
            for a in pt[1]:
                for b in pt[2]:
                    u = (a[0] - o[0], a[1] - o[1])
                    v = (b[0] - o[0], b[1] - o[1])
                    if (
                        u[0] * v[0] + u[1] * v[1]
                        or abs(u[0]) + abs(u[1]) != abs(v[0]) + abs(v[1])
                        or (u[0] and u[1])
                    ):
                        continue
                    C = [
                        (x, y, o[0] + x * u[0] + y * v[0], o[1] + x * u[1] + y * v[1])
                        for y in range(1, 16)
                        for x in range(1, 16)
                    ]
                    if any((not (0 <= p < W and 0 <= q < H) for _, _, p, q in C)):
                        continue
                    for c in range(3):
                        s = "".join(
                            (str(X[q, p, (x + 2 * y + c) % 3]) for x, y, p, q in C)
                        )
                        f = int(s[:208], 2).to_bytes(26, "big")
                        if zlib.crc32(f[:22]) == int.from_bytes(f[22:], "big"):
                            R.append(f)
    crc = [x for v in card for k, x in v.items() if "crc" in k.lower()]
    answer1 = None
    P = defaultdict(list)
    for f in R:
        P[f[0]].append(f[2:22])
    for t in itertools.product(*[P[k] for k in range(3)]):
        if zlib.crc32(b"".join(t)) in crc:
            answer1 = b"".join(t).decode()
    store(51, a1_0, answer1)


def record_52():
    """Record 52: Factory Interlock and Triangular Function."""
    X, data2 = map(only_file, load_files(52))
    data1 = data2
    data2 = X
    Jb = data2["jobs"]

    @lru_cache(None)
    def m(p, j, q):
        if all((x == 3 for x in p)):
            return max(j)
        r = 10**9
        for k in range(5):
            if p[k] < 3:
                r = min(r, m(*nx(p, j, q, k)))
        return r

    def nx(p, j, q, k):
        a, d = Jb[k][p[k]]
        e = max(j[k], q[a]) + d
        return (
            p[:k] + (p[k] + 1,) + p[k + 1 :],
            j[:k] + (e,) + j[k + 1 :],
            q[:a] + (e,) + q[a + 1 :],
        )

    s = ((0,) * 5, (0,) * 5, (0,) * 3)
    v = m(*s)
    o = []
    while len(o) < 15:
        for k in range(5):
            if s[0][k] < 3 and m(*nx(*s, k)) == v:
                s = nx(*s, k)
                o.append(k)
                break
    a0 = f"{v}|{join_values(o)}"
    w = data1["width"]
    P = data1["probes"]
    n = len(P)
    X = [sum(((x >> i & 1) << k for k, (x, _) in enumerate(P))) for i in range(w)]
    Y = [sum(((y >> i & 1) << k for k, (_, y) in enumerate(P))) for i in range(w)]
    basis = []

    def red(v, c=0):
        for b, q in basis:
            if v >> b.bit_length() - 1 & 1:
                v ^= b
                c ^= q
        return (v, c)

    def add(v, c):
        v, c = red(v, c)
        assert v
        basis.append((v, c))

    add((1 << n) - 1, 1 << w)
    F = []
    for i in range(w):
        t, c = red(Y[i] ^ X[i])
        f = []
        if i < 2:
            assert t == 0
            f = [(c, None)]
        else:
            for j, k in itertools.combinations(range(i), 2):
                u, d = red(X[j] & X[k])
                if u == t:
                    f.append((c ^ d, (j, k)))
        assert len(f) == 1, (i, len(f))
        F.append(f[0])
        add(X[i], 1 << i)
    pc = lambda v: bin(v).count("1") & 1

    def inv(y):
        x = 0
        for i, (c, q) in enumerate(F):
            b = y >> i & 1 ^ pc(c & (x | 1 << w))
            if q:
                b ^= x >> q[0] & x >> q[1] & 1
            x |= b << i
        return x

    answer1 = (
        b"".join((inv(t).to_bytes(3, "little") for t in data1["target"]))
        .rstrip(b"\x00")
        .decode("latin1")
    )
    check_sha(answer1, data1)
    store(52, a0, answer1)


def record_53():
    """Record 53: Threefold Budget and Archive of Echoes: Broken Directory."""
    X, F = load_files(53)
    data2 = only_file(X)
    I = sorted(data2["items"], key=lambda i: i["id"])
    n = len(I)
    suf = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        suf[i] = suf[i + 1] + I[i]["value"]

    def frac(i, b):
        r = 10**9
        for k in range(3):
            c = b[k]
            v = 0
            for co, va in srt[i][k]:
                if co <= c:
                    c -= co
                    v += va
                else:
                    v += va * c / co
                    break
            r = min(r, v)
        return r

    srt = [
        [
            sorted(
                ((it["costs"][k], it["value"]) for it in I[i:]),
                key=lambda t: -t[1] / (t[0] + 1e-09),
            )
            for k in range(3)
        ]
        for i in range(n + 1)
    ]
    best = [-1, None]

    def go(i, b, v, ch):
        if v > best[0]:
            best[:] = [v, ch]
        if i == n or v + frac(i, b) <= best[0]:
            return
        c = I[i]["costs"]
        if all((p >= q for p, q in zip(b, c))):
            go(
                i + 1,
                [p - q for p, q in zip(b, c)],
                v + I[i]["value"],
                ch + [I[i]["id"]],
            )
        go(i + 1, b, v, ch)

    go(0, data2["budgets"], 0, [])
    a0 = f"{best[0]}|{join_values(best[1])}"
    data2 = F
    card = data2["directory-card.json"]
    bl = defaultdict(set)
    cnt = 0
    for k, v in data2.items():
        if not k.startswith("frag"):
            continue
        r = base64.b64decode(v["base64"])
        for rev in "AB":
            if rev == "A":
                pt, o, ln, crc = (
                    r[0],
                    r[1],
                    int.from_bytes(r[2:4], "little"),
                    int.from_bytes(r[4:8], "little"),
                )
            else:
                crc, o, pt, ln = (
                    int.from_bytes(r[:4], "big"),
                    r[4],
                    r[5],
                    int.from_bytes(r[6:8], "big"),
                )
            p = r[8:]
            if ln != len(p) or ln % 2:
                continue
            w = (pt ^ o * 29) & 255
            p = bytes((x ^ w for x in p))
            d = b""
            for i in range(0, ln, 2):
                c, x = (p[i], p[i + 1]) if rev == "A" else (p[i + 1], p[i])
                if not c:
                    break
                d += bytes([x]) * c
            else:
                q = 0
                t = []
                for x in d:
                    q ^= x
                    t.append(q)
                t = bytes(t)
                if zlib.crc32(t) == crc:
                    bl[o, pt].add((t, crc))
                    cnt += 1
    n = card["blocks"]
    answer2 = None

    def go(i, tag, ac):
        nonlocal answer2
        if answer2:
            return
        if i == n:
            if ac[-1][1] == card["terminal_crc32"]:
                f = b"".join((t for t, _ in ac))
                if hashlib.sha256(f).hexdigest() == card["archive_sha256"]:
                    answer2 = f.decode()
            return
        for z in bl.get((i % 8, tag), ()):
            if z not in ac:
                go(i + 1, z[1] & 255, ac + [z])

    go(0, 0, [])
    store(53, a0, answer2)


def record_54():
    """Record 54: Parity Cathedral: Twin Choirs and Causal Order."""
    data1, data2 = map(only_file, load_files(54))
    p = data1["modulus"]
    d = data1["degree_each"]
    R = [(r["x"], r.get("unordered_pair")) for r in data1["rows"]]
    R = [(x, q) for x, q in R if q and None not in q]
    rows = [(x, sum(q) % p, q[0] * q[1] % p) for x, q in R]
    while 1:
        s = solve_mod(
            [
                [pow(x, i, p) for i in range(d + 1)] + [y]
                for x, y, _ in random.sample(rows, d + 1)
            ],
            p,
        )
        if s and sum((poly_eval(s, x, p) != y for x, y, _ in rows)) <= 9:
            break
    bad = sorted((x for x, y, _ in rows if poly_eval(s, x, p) != y))
    gdr = [r for r in rows if r[0] not in bad]
    m = 2 * d + 1
    q = solve_mod([[pow(x, i, p) for i in range(m)] + [z] for x, _, z in gdr[:m]], p)
    assert all((poly_eval(q, x, p) == z for x, _, z in gdr))
    D = [
        (sum((s[i] * s[k - i] for i in range(d + 1) if 0 <= k - i <= d)) - 4 * q[k]) % p
        for k in range(m)
    ]
    lead = next((r for r in range(1, p) if r * r % p == D[-1]))
    h = [0] * (d + 1)
    h[d] = lead
    iv = pow(2 * lead, -1, p)
    for k in range(d - 1, -1, -1):
        t = sum((h[i] * h[d + k - i] for i in range(k + 1, d) if k < d + k - i <= d))
        h[k] = (D[d + k] - t) * iv % p
    i2 = pow(2, -1, p)
    u, v = sorted(
        [
            [(a + e) * i2 % p for a, e in zip(s, h)],
            [(a - e) * i2 % p for a, e in zip(s, h)],
        ]
    )
    assert all(
        (
            {poly_eval(u, x, p), poly_eval(v, x, p)} == set(z)
            for x, z in R
            if x not in bad
        )
    )
    answer1 = f"{join_values(u)}|{join_values(v)}|{join_values(bad)}"
    a0 = answer1
    data1 = data2
    ev = data1["events"]
    bef = set(map(tuple, data1["precedence"]))
    for k in ev:
        for i in ev:
            if (i, k) in bef:
                for j in ev:
                    if (k, j) in bef:
                        bef.add((i, j))
    lo = {e: sum(((x, e) in bef for x in ev)) for e in ev}
    hi = {e: 23 - sum(((e, x) in bef for x in ev)) for e in ev}
    G = []
    for g in data1["groups"]:
        m = sorted(g["members"])
        c = []
        for t in itertools.product(*[range(lo[e], hi[e] + 1) for e in m]):
            if (
                sum(t) == g["slot_sum"]
                and sum(((i + 1) * x for i, x in enumerate(t))) == g["weighted"]
                and (len(set(t)) == 4)
                and all(
                    (
                        t[i] < t[j] or (m[i], m[j]) not in bef
                        for i in range(4)
                        for j in range(4)
                    )
                )
            ):
                c.append(dict(zip(m, t)))
        G.append(c)
    G.sort(key=len)
    out = []

    def go(i, p):
        if i == 6:
            s = join_values(sorted(p, key=p.get))
            if zlib.crc32(s.encode()) == data1["order_crc32"]:
                out.append(s)
            return
        us = set(p.values())
        for c in G[i]:
            if us & set(c.values()):
                continue
            if any(
                (
                    (a, b) in bef and x > y or ((b, a) in bef and y > x)
                    for a, x in c.items()
                    for b, y in p.items()
                )
            ):
                continue
            go(i + 1, {**p, **c})

    go(0, {})
    answer1 = out[0]
    store(54, a0, answer1)


# --- main ---


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "Feral_Circuit3.vcd"
    with open(path) as capture:
        control = next(l for l in capture if l.startswith("$comment CONTROL"))
    control = json.loads(control[len("$comment CONTROL ") : control.rindex("$end")])

    samples = read_capture(path)
    previous, crc = recover_dispatch(samples)
    if crc != control["anchor_crc32"]:
        sys.exit("dispatch CRC32 mismatch")
    print("dispatch:", previous.decode())
    RECORDS.extend(split_archive(samples, control["archive_bytes"]))

    last = control["count"]
    for number in range(1, last):
        titles, OPENED[number] = parse_record(decrypt(number, previous))
        globals()[f"record_{number:02}"]()
        previous = ANSWERS[number].encode()
        print(f"[{number:02}/{last}] {' + '.join(titles)}", flush=True)
    print(decrypt(last, previous).decode())


if __name__ == "__main__":
    main()
