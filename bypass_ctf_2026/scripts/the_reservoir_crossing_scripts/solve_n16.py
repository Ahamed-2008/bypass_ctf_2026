import json, hashlib
from nb_util import decrypt_page

with open('page_16.json') as f:
    p16 = json.load(f)
j = p16['evidence'][0]['json']
bases = j['bases']
probes = j['probes']
target = j['target']
ans_sha = j['answer_sha256']
K = len(bases)

def to_mr(x):
    digits = []
    for b in bases:
        digits.append(x % b)
        x //= b
    assert x == 0
    return digits

def from_mr(digits):
    val = 0
    mult = 1
    for d, b in zip(digits, bases):
        val += d * mult
        mult *= b
    return val

# Find permutation: exported[ep] == canonical[cp]
enc_probes = [(to_mr(v), vec) for v, vec in probes]
mapping = {} # canonical_pos -> exported_pos
for cp in range(K):
    cands = []
    for ep in range(K):
        if all(vec[ep] == can[cp] for can, vec in enc_probes):
            cands.append(ep)
    assert len(cands) == 1, f"cp={cp} cands={cands}"
    mapping[cp] = cands[0]

print("Permutation (canonical_pos -> exported_pos):", mapping)
assert len(set(mapping.values())) == K

target_can = [target[mapping[cp]] for cp in range(K)]
ans = str(from_mr(target_can))
assert hashlib.sha256(ans.encode('utf-8')).hexdigest() == ans_sha
print("Answer:", ans, "(SHA256 verified!)")

p17 = decrypt_page(17, ans)
print("\n--- PAGE 17 ---")
print(p17[:2000])
if len(p17) > 2000:
    print(f"... (total length {len(p17)})")
