import json,base64,hashlib,sys
from Crypto.Cipher import AES
B=sys.argv[1]+'/';L=lambda f:json.load(open(B+f))
m=L('machine.json');W=m['wiring'];I=m['wiring_inverse'];lp=m['letter_path'];Es=[set(e) for e in m['engage']]
par=m['linkage']['parent'];kids=[m['linkage']['children'][str(i)] for i in range(10)]
def step(w,d,n):
    vis=[];fr=None
    while True:
        w[n]=(w[n]+d[n])%26;vis.append(n)
        if fr is not None and w[fr]>w[n]: d[n]=-d[n]
        if w[n] in Es[n]: x=par[n]
        else: x=-1 if not kids[n] else kids[n][0] if len(kids[n])==1 or d[n]==1 else kids[n][1]
        if x<0 or x in vis: return n
        fr=n;n=x
def run(start,text,dec=False):
    w=start[:];d=[1]*10;ptr=7;out='';tr=[]
    for ch in text:
        x=ord(ch)-65;p=x
        for k in (lp[::-1] if dec else lp): x=((I if dec else W)[k][(x+w[k])%26]-w[k])%26
        out+=chr(65+x)
        if dec:p=x
        ptr=step(w,d,(p+w[ptr])%10);tr.append(w[:])
    return out,tr
ok=tot=0
for r in L('short_records.json')['records']:
    o,t=run(r['start_windows'],r['plaintext']);tot+=1;g=o==r['ciphertext'] and t==r['windows_after_each_press'];ok+=g
    if not g:print('FAIL',r['id'])
for r in L('samples.json')['messages']:
    o,t=run(r['start_windows'],r['plaintext']);e=[];k=0
    for n in r['word_lengths']:k+=n;e.append(t[k-1])
    tot+=1;g=o==r['ciphertext'] and e==r['word_end_windows'];ok+=g
    if not g:print('FAIL',r['id'],sum(a==b for a,b in zip(o,r['ciphertext'])),len(o))
print('verified',ok,'/',tot)
f=L('final.json');pt,t=run(f['start_windows'],f['ciphertext'],True);end=','.join(map(str,t[-1]));print(pt,end)
assert run(f['start_windows'],pt)[0]==f['ciphertext']
key=hashlib.sha256(b'PALIMPSEST-v1|'+pt.encode()+b'|'+end.encode()).digest();print('key',key.hex())
g=L('flag.enc');b=lambda k:base64.b64decode(g[k])
print(AES.new(key,AES.MODE_GCM,nonce=b('nonce_b64')).decrypt_and_verify(b('ciphertext_b64'),b('tag_b64')).decode())