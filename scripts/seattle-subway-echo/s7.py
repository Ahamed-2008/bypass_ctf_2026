import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 7: Lane Permutation + Black Pendulum
import json,hashlib,base64,collections
import numpy as np
R=json.load(open(sys.argv[1]))
o={x['name']:x for x in R[0]['observations']};C=o['card.json']['json']
cal=[(bytes.fromhex(a),bytes.fromhex(b)) for a,b in C['calibration']]
pm={j:collections.Counter((i,a[i]^b[j]) for a,b in cal for i in range(8)).most_common(1)[0][0] for j in range(8)}
L=[base64.b64decode(o[f'lanes/{j}.bin']['base64']) for j in range(8)];out=bytearray()
for w in range(len(L[0])):
    word=[0]*8
    for j in range(8): i,m=pm[j];word[i]=L[j][w]^m
    out+=bytes(word)
out=bytes(out[:C['size']]);assert hashlib.sha256(out).hexdigest()==C['archive_sha256']
a1=out[256:304].decode()
J=R[1]['observations'][0]['json'];imp=np.array(J['impulses']);T=len(imp)
xs=np.arange(J['initial_x_bounds'][0],J['initial_x_bounds'][1]+1);vs=np.arange(J['initial_v_bounds'][0],J['initial_v_bounds'][1]+1)
X0,V0=[a.ravel() for a in np.meshgrid(xs,vs,indexing='ij')]
rd=J['readings'];res=[]
for d in range(J['divisors'][0],J['divisors'][1]+1):
    x=X0.copy();v=V0.copy();H=[]
    for t in range(T):
        v=v+imp[t]-np.floor_divide(x,d);x=x+v;H.append(x.copy())
    for c in np.nonzero(x==J['final_position'])[0]:
        hist=[h[c] for h in H]
        for k in range(J['clock_shifts'][0],J['clock_shifts'][1]+1):
            for g in J['gain_options']:
                try: diffs=[r['sensor']-g*hist[r['tick']+k] for r in rd]
                except IndexError: continue
                b,cn=collections.Counter(diffs).most_common(1)[0]
                if cn==len(rd)-J['corrupt_count'] and J['bias_bounds'][0]<=b<=J['bias_bounds'][1]:
                    fv=int(V0[c]);fx=int(X0[c])
                    for t in range(T): fv=fv+int(imp[t])-fx//d;fx=fx+fv
                    bad=sorted(r['tick'] for r,df in zip(rd,diffs) if df!=b)
                    res.append(f"{X0[c]},{V0[c]},{d},{fv},{k},{g},{b}|"+','.join(map(str,bad)))
assert len(res)==1
print(json.dumps([a1,res[0]]))
