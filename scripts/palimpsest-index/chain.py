import pickle, hashlib, struct, itertools, sys, zlib
R=pickle.load(open(sys.argv[1],'rb'))
H=R[b'HIX2']; P=R[b'PLF2']
OFF={0:7876, 1:3379}
def near(m,t,w=8): return [p for p in P if p['medium']==m and abs(p['local']-(t+OFF[m]))<=w]
good={}  # seq -> list of (h, payload)
for h in H:
    for a in near(0,h['tick']):
        for bb in near(1,h['tick']):
            for A,B in ((a,bb),(bb,a)):
                pl=bytes(x^y for x,y in zip(A['frag']+B['frag'], h['prev']))
                d=hashlib.sha256(struct.pack('>HI',h['seq'],h['tick'])+h['id']+h['prev']+pl).digest()
                if d==h['sha']: good.setdefault(h['seq'],[]).append((h,pl,A['medium']))
print({k:len(v) for k,v in sorted(good.items())})
# follow chain from seq 0 (prev zero)
chain=[]; prev=bytes(32)
for s in sorted(good):
    c=[g for g in good[s] if g[0]['prev']==prev]
    if len(c)!=1: print('seq',s,'candidates',len(c)); 
    if not c: break
    h,pl,_=c[0]; chain.append(pl); prev=h['sha']
print(len(chain))
for pl in chain: print(pl)
pickle.dump(chain, open(sys.argv[2],'wb'))