import sys
T=42633015
e=[];t=0
for l in open(sys.argv[1]):
    l=l.strip()
    if l[:1]=='#': t=int(l[1:])
    elif l in('0d','1d'): e.append((t,l[0]))
assert all((b[0]-a[0])%T==0 for a,b in zip(e,e[1:]))
bits=''.join(a[1]*((b[0]-a[0])//T) for a,b in zip(e,e[1:]))+'1'*12
raw=[];i=0
while i<=len(bits)-10:
    if bits[i]=='1': i+=1; continue
    assert bits[i+9]=='1'
    raw.append(int(bits[i+1:i+9][::-1],2)); i+=10
msg={}
for a,c,x in zip(*[iter(raw)]*3):
    if a^c==x: assert a not in msg; msg[a]=c
swap=lambda b:(b>>4|b<<4)&255
K=msg[0]^swap(ord('B'))
flag=''.join(chr(swap(msg[i]^((K+i)&255))) for i in range(len(msg)))
print(hex(K),len(msg),flag)
ok=[k for k in range(256) if all(32<=swap(msg[i]^((k+i)&255))<127 for i in range(len(msg)))]
print('keys giving all-printable:',[hex(k) for k in ok])
