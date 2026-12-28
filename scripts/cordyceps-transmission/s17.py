import sys;sys.path.insert(0,'.')
from lib import *
from fractions import Fraction as Fr
q=load(17);d=J(q[0]);R=[(r['x'],*r['unordered_pair']) for r in d['rows'] if r['unordered_pair']]
A='|'.join(','.join(map(str,l)) for l in twin(R,d['degree_each'],d['modulus'],d['bad_pairs']));print(A)
d=J(q[1]);t=Fr(int(d['tag_hex'],16),1<<d['denominator_power']);S=sum(d['weights']);m=''
for _ in range(d['length']):
    v=t*S;c=0
    for a,w in zip(d['alphabet'],d['weights']):
        if v<c+w:break
        c+=w
    m+=a;t=(v-c)/w
print(m,zlib.crc32(m.encode())==d['crc32']);save(17,A,m)
