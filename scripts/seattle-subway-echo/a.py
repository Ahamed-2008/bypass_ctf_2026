# RIFF chunk parser + quick look at the calibration impulses
import struct,json,sys
def chunks(b):
    p=12;o=[]
    while p+8<=len(b):
        i=b[p:p+4];n=struct.unpack('<I',b[p+4:p+8])[0];o.append((i,b[p+8:p+8+n]));p+=8+n+(n&1)
    return o
if __name__=='__main__':
    b=open(sys.argv[1],'rb').read();c=chunks(b)
    print([(i,len(d)) for i,d in c])
    print(dict(c).get(b'bCFG',b'').decode(errors='replace'))
