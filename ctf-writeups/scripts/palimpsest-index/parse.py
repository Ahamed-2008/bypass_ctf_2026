import zlib, struct, collections, sys, pickle
b=open(sys.argv[1],'rb').read()
L={b'CLK2':13, b'HIX2':82, b'PLF2':25}
R=collections.defaultdict(list); bad=collections.Counter()
for i in range(0,len(b),512):
    s=b[i:i+512]; m=s[:4]
    if m not in L: continue
    n=L[m]; ok=zlib.crc32(s[:n])==struct.unpack('>I',s[n:n+4])[0]
    if not ok: bad[m]+=1; continue
    if m==b'CLK2': R[m].append(dict(sec=i//512, medium=s[4], ref=struct.unpack('>I',s[5:9])[0], local=struct.unpack('>I',s[9:13])[0]))
    if m==b'HIX2': R[m].append(dict(sec=i//512, seq=struct.unpack('>H',s[4:6])[0], tick=struct.unpack('>I',s[6:10])[0], id=s[10:18], prev=s[18:50], sha=s[50:82]))
    if m==b'PLF2': R[m].append(dict(sec=i//512, medium=s[4], local=struct.unpack('>I',s[5:9])[0], frag=s[9:25]))
print({k:len(v) for k,v in R.items()}, dict(bad))
pickle.dump(dict(R), open(sys.argv[2],'wb'))