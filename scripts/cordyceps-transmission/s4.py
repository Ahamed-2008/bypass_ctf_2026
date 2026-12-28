import json,itertools,zlib
from ortools.sat.python import cp_model
o=json.load(open('r4.json'))['cryptograms']
c=o[0]['observations'][0]['json'];t=o[0]['observations'][1]['json']
print(t['plane_tags'],c['planes'],{k:v for k,v in t.items() if k not in('training',)})
def enc(n):
    b=[0]*8;b[3],b[5],b[6],b[7]=n>>3&1,n>>2&1,n>>1&1,n&1
    b[1]=b[3]^b[5]^b[7];b[2]=b[3]^b[6]^b[7];b[4]=b[5]^b[6]^b[7];return b[1:]
C=[enc(n) for n in range(16)];mp=[]
for i in range(7):
    s=sorted(((sum(C[n][k]^p==w[i] for n,w in t['training']),k,p) for k in range(7) for p in(0,1)),reverse=True);mp.append(s[0]);print(s[:2])
N=c['word_count'];pl={g:c['bits'][i*N:(i+1)*N] for i,g in enumerate(c['planes'])}
A=None
for order in ([q['tag'] for q in sorted(t['plane_tags'],key=lambda q:q['actual_plane'])],):
    ns=[]
    for w in range(N):
        b=[0]*8
        for i in range(7):b[mp[i][1]+1]=int(pl[order[i]][w])^mp[i][2]
        s=0
        for i in range(1,8):
            if b[i]:s^=i
        if s:b[s]^=1
        ns.append(b[3]*8+b[5]*4+b[6]*2+b[7])
    B=bytes(ns[i]*16+ns[i+1] for i in range(0,N,2));print(B,zlib.crc32(B[:-4])==int.from_bytes(B[-4:],'big'))
    A=B[:-4].decode()+'|'+','.join(str(m[1]) for m in mp)+'|'+''.join(str(m[2]) for m in mp)
d=o[1]['observations'][0]['json'];W,H=d['width'],d['height'];m=cp_model.CpModel()
x=[m.NewIntVar(0,d['max_cell'],f'x{i}') for i in range(W*H)]
for r in range(H):m.Add(sum(x[r*W:r*W+W])==d['row_totals'][r])
for k in range(W):m.Add(sum(x[k::W])==d['column_totals'][k])
bs=[]
for q in d['measurements']:
    b=m.NewBoolVar(q['id']);e=sum(a*v for a,v in zip(q['mask'],x));m.Add(e==q['reading']).OnlyEnforceIf(b.Not());m.Add(e!=q['reading']).OnlyEnforceIf(b);bs.append(b)
m.Add(sum(bs)==d['faults'])
s=cp_model.CpSolver();s.parameters.num_workers=4;s.parameters.max_time_in_seconds=400
print(s.StatusName(s.Solve(m)),s.WallTime())
g=''.join(str(s.Value(v)) for v in x);bad=','.join(sorted(q['id'] for q,b in zip(d['measurements'],bs) if s.Value(b)))
open('a4.txt','w').write(A+'\n'+g+'|'+bad);print(g,bad)
