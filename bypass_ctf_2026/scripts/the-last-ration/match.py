import json, sys, itertools, random
P = 2147483647
d = json.load(open(sys.argv[1]))
T = [x['tickets'] for x in d['dispatchers']]
inv = lambda x: pow(x % P, -1, P)
def match(A, B):
    SB = set(B)
    for attempt in range(50):
        a, b, c, dd, e = random.sample(A, 5)
        lam = lambda x: (x-a)*(c-b) % P * inv((x-b)*(c-a)) % P
        ld, le = lam(dd), lam(e)
        for p, q, r in itertools.permutations(B, 3):
            k = (r-q) * inv(r-p) % P
            def back(l):
                den = (k-l) % P
                return None if den == 0 else (p*k - l*q) * inv(den) % P
            if back(ld) in SB and back(le) in SB:
                m = {x: back(lam(x)) for x in A if x not in (b,)}
                m[a] = p; m[b] = q; m[c] = r
                pairs = {x: y for x, y in m.items() if y in SB}
                if len(pairs) >= 60:
                    return pairs
    raise SystemExit("no match")
m01 = match(T[0], T[1]); m02 = match(T[0], T[2])
core = [x for x in T[0] if x in m01 and x in m02]
print(len(m01), len(m02), len(core))
json.dump({"core0": core, "m01": {str(k): v for k, v in m01.items()}, "m02": {str(k): v for k, v in m02.items()}}, open(sys.argv[2], "w"))