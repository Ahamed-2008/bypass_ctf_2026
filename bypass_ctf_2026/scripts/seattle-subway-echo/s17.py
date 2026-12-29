import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 17: Archive of Echoes + Parity Cathedral
import json,zlib,struct,base64,hashlib
from pairs import recover
R=json.load(open(sys.argv[1]))
o={x['name']:x for x in R[0]['observations']};card=o['directory-card.json']['json'];cands=set()
for n,ob in o.items():
    if not n.startswith('frag'): continue
    b=base64.b64decode(ob['base64'])
    if len(b)<8: continue
    for rev in 'AB':
        if rev=='A': pt,ordn,ln,crc=struct.unpack('<BBHI',b[:8])
        else: crc,ordn,pt,ln=struct.unpack('>IBBH',b[:8])
        st=b[8:]
        if len(st)!=ln or ln%2: continue
        k=(pt^(ordn*29))&255;w=bytes(c^k for c in st);ex=[]
        for i in range(0,len(w),2):
            c,v=(w[i],w[i+1]) if rev=='A' else (w[i+1],w[i])
            if c==0: ex=None;break
            ex+=[v]*c
        if ex is None: continue
        pv=0;pl=bytearray()
        for d in ex: x=d^pv;pl.append(x);pv=x
        if zlib.crc32(pl)==crc: cands.add((ordn,pt,crc,bytes(pl)))
N=card['blocks'];sols=[]
def dfs(chain,prev):
    if len(chain)==N:
        a=b''.join(c[3] for c in chain)
        if prev==card['terminal_crc32'] and hashlib.sha256(a).hexdigest()==card['archive_sha256']: sols.append(a)
        return
    for c in cands:
        if c[0]==len(chain)%8 and c[1]==(prev&255 if chain else 0): dfs(chain+[c],c[2])
dfs([],0);assert len(sols)==1;a1=sols[0].decode()
J=R[1]['observations'][0]['json']
rows=[(r['x'],r['unordered_pair']) for r in J['rows'] if r['unordered_pair']]
lo,hi,badx=recover(rows,J['modulus'],J['degree_each'],J['bad_pairs'])
print(json.dumps([a1,f"{','.join(map(str,lo))}|{','.join(map(str,hi))}|{','.join(map(str,badx))}"]))
