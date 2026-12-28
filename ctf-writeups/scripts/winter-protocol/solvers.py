import json, base64, itertools, sys
REG={}
def reg(name):
    def d(f): REG[name]=f; return f
    return d

@reg('Carry Cipher')
def carry(c,obs):
    o=obs['observations.json']['json']; p=o['p']; pr=o['probes']; tg=o['target']
    def run(a,b,S,xs):
        ys=[]
        for x in xs:
            y=(a*x+b+S)%p; ys.append(y); S=(3*S+5*x+y)%p
        return ys
    x0,y0=pr[0][0][0],pr[0][1][0]
    for a in range(1,p):
        for S in range(p):
            b=(y0-a*x0-S)%p
            if b==0: continue
            if all(run(a,b,S,xs)==ys for xs,ys in pr):
                out=[]; St=S
                for y in tg:
                    x=(y-b-St)*pow(a,-1,p)%p; out.append(x); St=(3*St+5*x+y)%p
                return bytes(out).decode()
    raise Exception('no params')

def ppm(b64):
    d=base64.b64decode(b64)
    parts=d.split(b'\n',3); assert parts[0]==b'P6'
    w,h=map(int,parts[1].split()); px=parts[3][:w*h*3]
    return w,h,[[tuple(px[(y*w+x)*3:(y*w+x)*3+3]) for x in range(w)] for y in range(h)]

@reg('Mosaic of Salt: Damaged Tesserae')
def mosaic(c,obs):
    card=obs['mural-card.json']['json']; n=card['size']; th=card['threshold']; anchor=card['anchor']
    tiles={}
    for k,o in obs.items():
        if k.startswith('tiles/'): tiles[k[6:].rsplit('.',1)[0]]=ppm(o['base64'])
    def edges(img):
        w,h,P=img
        top=[P[0][x] for x in range(1,w-1)]
        right=[P[y][w-1] for y in range(1,h-1)]
        bot=[P[h-1][x] for x in range(w-2,0,-1)]
        left=[P[y][0] for y in range(h-2,0,-1)]
        return [top,right,bot,left]  # clockwise
    E={t:edges(im) for t,im in tiles.items()}
    # orientation k (clockwise quarter turns applied): side s of final = original side (s-k)%4
    def side(t,k,s): return E[t][(s-k)%4]
    dark=lambda e: all(ch<=6 for px in e for ch in px)
    def dist(e1,e2):
        return sum(abs(a-b) for p1,p2 in zip(e1,reversed(e2)) for a,b in zip(p1,p2))
    ids=list(tiles)
    DK={(t,k,s):dark(side(t,k,s)) for t in ids for k in range(4) for s in range(4)}
    # placement backtracking
    grid=[[None]*n for _ in range(n)]; used=set(); sols=[]
    def fits(t,k,r,cc):
        for s in range(4):
            out=(s==0 and r==0) or (s==1 and cc==n-1) or (s==2 and r==n-1) or (s==3 and cc==0)
            if out!=DK[(t,k,s)]: return False
        if r>0:
            u,uk=grid[r-1][cc]
            if dist(side(t,k,0),side(u,uk,2))>th: return False
        if cc>0:
            l,lk=grid[r][cc-1]
            if dist(side(t,k,3),side(l,lk,1))>th: return False
        return True
    def bt(i):
        if len(sols)>1: return
        if i==n*n: sols.append([row[:] for row in grid]); return
        r,cc=divmod(i,n)
        cands=[anchor] if i==0 else [t for t in ids if t not in used]
        for t in cands:
            for k in range(4):
                if fits(t,k,r,cc):
                    grid[r][cc]=(t,k); used.add(t); bt(i+1); used.discard(t); grid[r][cc]=None
    bt(0)
    if len(sols)!=1: raise Exception(f'{len(sols)} solutions')
    return ','.join(f'{t}:{k}' for row in sols[0] for t,k in row)