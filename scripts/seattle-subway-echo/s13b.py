import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 13b: Quiet Carrier - search offset x timing x code via sync correlation, despread, Hamming
import json,zlib
import numpy as np
R=json.load(open(sys.argv[1]));cap=np.load(sys.argv[2])
rc=[x for x in R[1]['observations'] if x['name']=='receiver.json'][0]['json']
codes=np.array(rc['chip_candidates'],float);sync=np.array([1 if c=='1' else -1 for c in rc['sync']])
nb=16+rc['payload_bytes']*2*7;nchips=nb*31
def chips(off,base,per):
    k=np.arange(1,nchips+1);ln=base+(k%per==0);st=off+np.concatenate([[0],np.cumsum(ln)[:-1]])
    if st[-1]+ln[-1]>len(cap): return None
    cs=np.cumsum(np.concatenate([[0],cap]));return (cs[st+ln]-cs[st])/ln
res=[]
for base in rc['base_candidates']:
    for per in rc['extra_period_candidates']:
        for off in range(rc['start_interval'][0],rc['start_interval'][1]+1):
            c=chips(off,base,per)
            if c is None: continue
            B=c[:16*31].reshape(16,31)@codes.T
            sc=(sync[:,None]*B).sum(0)/np.abs(B).sum(0).clip(1e-9)
            for ci in range(10): res.append((abs(sc[ci])*np.abs(B[:,ci]).mean(),off,base,per,ci,np.sign(sc[ci])))
res.sort(reverse=True)
def ham(b):
    b=[0]+list(b);s=0
    for i in range(1,8):
        if b[i]: s^=i
    if s: b[s]^=1
    return b[3]<<3|b[5]<<2|b[6]<<1|b[7]
GEN=None
for _,off,base,per,ci,pol in res[:40]:
    bits=(chips(off,base,per).reshape(nb,31)@codes[ci])*pol>0
    pay=bits[16:].astype(int);n=rc['payload_bytes']*2
    nib=[ham([pay[pos*n+w] for pos in range(7)]) for w in range(n)]   # column-major de-interleave
    by=bytes(nib[i]<<4|nib[i+1] for i in range(0,n,2))
    if zlib.crc32(by[:32])==int.from_bytes(by[32:],'big'): GEN=by[:32].decode();break
print(json.dumps([json.load(open(sys.argv[3]))[0],GEN]))
