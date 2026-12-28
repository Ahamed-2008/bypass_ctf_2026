import struct,sys,os
s=int(sys.argv[1]);o=open(f'raw{s}','rb').read();i=4;k=0
while i<len(o):
    h,n=struct.unpack('>II',o[i:i+8])
    if h>len(o)-i: print('tail',len(o)-i,o[i:i+100]);break
    i+=8;print(f'--- [{k}]',o[i:i+h].decode());i+=h;d=f'rec{s:02}_{k}';os.makedirs(d,exist_ok=True)
    for _ in range(n):
        a,z=struct.unpack('>HI',o[i:i+6]);i+=6;nm=os.path.basename(o[i:i+a].decode());i+=a;open(d+'/'+nm,'wb').write(o[i:i+z]);print('FILE',nm,z,o[i:i+250]);i+=z
    k+=1