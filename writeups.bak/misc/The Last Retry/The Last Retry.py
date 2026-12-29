#!/usr/bin/env python3
# The Last Retry - BYPASS CTF. Forges the client "gesture recognition"
# feature objects and POSTs them to /api/run for all 24 rounds.
# Stdlib only (no pip). Run: python3 "The Last Retry.py"
import json, math, socket, http.client

# This box has no IPv6 route; force IPv4 so sockets do not hang.
_gai = socket.getaddrinfo
socket.getaddrinfo = lambda h,p,*a,**k: [r for r in _gai(h,p,*a,**k) if r[0]==socket.AF_INET] or _gai(h,p,*a,**k)

HOST = 'lastretry.isdf.tech'
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'

L = 0.22
W = [0.5, 0.78, 0.0]
MCP = {'index':[-0.42,-0.92],'middle':[-0.02,-1.00],'ring':[0.34,-0.92],'pinky':[0.60,-0.78]}
SEG = {'index':[0.46,0.30,0.24],'middle':[0.52,0.32,0.26],'ring':[0.46,0.30,0.24],'pinky':[0.36,0.24,0.20]}
SPREAD = {'index':-0.16,'middle':0.0,'ring':0.14,'pinky':0.30}

def vadd(a,b): return [a[0]+b[0],a[1]+b[1],a[2]+b[2]]
def mcpPt(f): m=MCP[f]; return [W[0]+m[0]*L, W[1]+m[1]*L, 0.0]

def finger(f, state):
    m=mcpPt(f); seg=[s*L for s in SEG[f]]
    if state=='ext':
        dv=[SPREAD[f],-1,0]; n=math.hypot(dv[0],dv[1]); d=[dv[0]/n,dv[1]/n,0]
        pip=vadd(m,[d[0]*seg[0],d[1]*seg[0],0]); dip=vadd(pip,[d[0]*seg[1],d[1]*seg[1],0]); tip=vadd(dip,[d[0]*seg[2],d[1]*seg[2],0])
        return [m,pip,dip,tip]
    pip=vadd(m,[SPREAD[f]*0.3*L,-seg[0]*0.75,-0.02*L]); dip=vadd(pip,[0,seg[1]*0.15,-seg[1]*1.0]); tip=vadd(dip,[0,seg[2]*0.9,-seg[2]*0.2])
    return [m,pip,dip,tip]

def thumb(mode):
    cmc=[W[0]-0.33*L,W[1]-0.18*L,0]; mcp=[W[0]-0.60*L,W[1]-0.40*L,0]
    if mode=='up':
        ip=vadd(mcp,[-0.30*L,-0.34*L,0]); return [cmc,mcp,ip,vadd(ip,[-0.22*L,-0.40*L,0])]
    if mode=='tuck':   # fold low across palm: thumb reads NOT extended, no pinch
        return [cmc,[W[0]-0.55*L,W[1]-0.25*L,0],[W[0]-0.45*L,W[1]-0.38*L,-0.04*L],[W[0]-0.35*L,W[1]-0.45*L,-0.05*L]]
    ip=vadd(mcp,[0.10*L,-0.30*L,-0.1*L]); return [cmc,mcp,ip,vadd(ip,[0.25*L,-0.20*L,-0.1*L])]

TIP={'index':8,'middle':12,'ring':16,'pinky':20}
def buildHand(spec):
    p=[None]*21; p[0]=list(W); base={'index':5,'middle':9,'ring':13,'pinky':17}
    for f in ('index','middle','ring','pinky'):
        s=finger(f,spec['fingers'][f]); b=base[f]; p[b],p[b+1],p[b+2],p[b+3]=s
    tm=spec['thumb']; th=thumb('pinch' if tm.startswith('pinch:') else tm)
    p[1],p[2],p[3],p[4]=th
    if tm.startswith('pinch:'):
        ft=p[TIP[tm.split(':')[1]]]
        p[4]=[ft[0]+0.006,ft[1]+0.004,ft[2]-0.01]
        p[3]=[(p[2][0]+p[4][0])/2+0.02*L,(p[2][1]+p[4][1])/2,(p[2][2]+p[4][2])/2-0.02*L]
    return p

def toLM(p): return [{'x':v[0],'y':v[1],'z':v[2],'visibility':1,'presence':1} for v in p]
def shiftX(lms,dx): return [dict(v,x=v['x']+dx) for v in lms]

def specFromRule(r):
    pat=r['pattern']; names=('index','middle','ring','pinky')
    fingers={f:('ext' if pat[i+1]==1 else 'curl' if pat[i+1]==0 else 'ext') for i,f in enumerate(names)}
    if r['pinch']: tm='pinch:'+r['pinch']
    elif r['fist']: tm='tuck'; fingers={f:'curl' for f in names}
    else: tm='up' if pat[0]==1 else 'tuck'
    if r['pinch'] and pat[names.index(r['pinch'])+1] is None: fingers[r['pinch']]='curl'
    return {'fingers':fingers,'thumb':tm}

def singleHand(r): return toLM(buildHand(specFromRule(r)))

# ruleFor() results for every single-hand target (pattern=[thumb,i,m,r,p]).
N=None
RULES={
 'palm':{'pattern':[1,1,1,1,1],'pinch':N,'fist':False},
 'fist':{'pattern':[0,0,0,0,0],'pinch':N,'fist':True},
 'peace':{'pattern':[0,1,1,0,0],'pinch':N,'fist':False},
 'point':{'pattern':[0,1,0,0,0],'pinch':N,'fist':False},
 'thumbs':{'pattern':[1,0,0,0,0],'pinch':N,'fist':False},
 'rock':{'pattern':[0,1,0,0,1],'pinch':N,'fist':False},
 'okay':{'pattern':[N,N,1,1,1],'pinch':'index','fist':False},
 'pinch':{'pattern':[N,N,N,N,N],'pinch':'index','fist':False},
 'pinch_index':{'pattern':[N,N,N,N,N],'pinch':'index','fist':False},
 'pinch_middle':{'pattern':[N,N,N,N,N],'pinch':'middle','fist':False},
 'pinch_ring':{'pattern':[N,N,N,N,N],'pinch':'ring','fist':False},
 'pinch_pinky':{'pattern':[N,N,N,N,N],'pinch':'pinky','fist':False},
 'pinky_only':{'pattern':[0,0,0,0,1],'pinch':N,'fist':False},
 'middle_only':{'pattern':[0,0,1,0,0],'pinch':N,'fist':False},
 'outer_two':{'pattern':[N,1,0,0,1],'pinch':N,'fist':False},
 'inner_two':{'pattern':[N,0,1,1,0],'pinch':N,'fist':False},
 'ring_pinky':{'pattern':[N,0,0,1,1],'pinch':N,'fist':False},
 'three':{'pattern':[0,1,1,1,0],'pinch':N,'fist':False},
 'shaka':{'pattern':[1,0,0,0,1],'pinch':N,'fist':False},
 'index_ring':{'pattern':[N,1,0,1,0],'pinch':N,'fist':False},
 'pinch_middle_open':{'pattern':[N,1,N,N,1],'pinch':'middle','fist':False},
 'pinch_ring_open':{'pattern':[N,1,1,N,N],'pinch':'ring','fist':False},
}
DUAL={
 'dual_1':('pinch_index','pinch_middle'),'dual_2':('pinch_ring','pinch_pinky'),
 'dual_3':('palm','inner_two'),'dual_4':('pinch_pinky','three'),
 'dual_5':('pinch_middle','shaka'),'dual_6':('pinch_ring','outer_two'),
 'dual_7':('middle_only','pinch_index'),'dual_8':('pinch_pinky','ring_pinky'),
 'dual_9':('pinch_middle_open','pinch_ring'),'dual_10':('pinch_ring_open','pinch_pinky'),
 'dual_11':('pinky_only','three'),'dual_12':('inner_two','shaka'),
 'dual_13':('pinch_ring','pinch_middle'),'dual_14':('pinch_pinky','pinch_index'),
 'dual_15':('three','pinch_middle_open'),'dual_16':('outer_two','pinch_ring_open'),
}

# Body-pose features: 9 points [nose,Lsh,Rsh,Lelb,Relb,Lwri,Rwri,Lhip,Rhip]
# in shoulder-normalised space, crafted to hit each recognizePose() branch.
P={'nose':[0,-0.68],'ls':[-0.5,0],'rs':[0.5,0],'lh':[-0.45,1.5],'rh':[0.45,1.5]}
def poseObj(le,re,lw,rw):
    return {'pose':[P['nose'],P['ls'],P['rs'],le,re,lw,rw,P['lh'],P['rh']],
            'hands':[],'world':[],'hints':[],'positions':[],'quality':[]}
POSES={
 'neutral':lambda:poseObj([-0.6,0.5],[0.6,0.5],[-0.55,1.0],[0.55,1.0]),
 'up':lambda:poseObj([-0.7,-0.5],[0.7,-0.5],[-0.6,-1.3],[0.6,-1.3]),
 'wide':lambda:poseObj([-0.8,0.0],[0.8,0.0],[-1.1,0.0],[1.1,0.0]),
 'cross':lambda:poseObj([-0.6,0.2],[0.6,0.2],[0.3,0.3],[-0.3,0.3]),
 'head':lambda:poseObj([-0.6,0.1],[0.6,0.1],[-0.4,-0.3],[0.4,-0.3]),
 'salute':lambda:poseObj([-0.5,-0.4],[0.6,0.5],[-0.3,-0.9],[0.55,1.0]),
 'mouth':lambda:poseObj([-0.4,0.2],[0.6,0.5],[-0.2,-0.3],[0.55,1.0]),
 'one':lambda:poseObj([-0.4,-0.6],[0.6,0.5],[-0.3,-1.3],[0.55,1.0]),
 'hips':lambda:poseObj([-0.9,0.7],[0.9,0.7],[-0.45,1.4],[0.45,1.4]),
}

def rnd(v): return round(v*1000)/1000.0
def d3(a,b): return math.sqrt(sum((a[i]-b[i])**2 for i in range(3)))
def clamp(x): return max(0.0,min(1.0,x))
def dist2(a,b): return math.hypot(a[0]-b[0],a[1]-b[1])
def normalizeHand(p,minScale):
    s=d3(p[0],p[9])
    if s<minScale: return None
    out=[[rnd((v[i]-p[0][i])/s) for i in range(3)] for v in p]
    return out if all(abs(x)<10 for v in out for x in v) else None

def featuresOf(hands):  # replicate the site's features() for crafted hands
    H=[];world=[];pos=[];qual=[];hints=[]
    for h in hands:
        raw=[[v['x'],v['y'],v.get('z',0)] for v in h]
        img=normalizeHand(raw,0.012)
        if img is None: continue
        H.append(img)
        pos.append(rnd(1-h[0]['x']))
        span=max(dist2((h[0]['x'],h[0]['y']),(h[9]['x'],h[9]['y'])),
                 dist2((h[5]['x'],h[5]['y']),(h[17]['x'],h[17]['y'])))
        inf=sum(1 for v in h if -0.015<v['x']<1.015 and -0.015<v['y']<1.015)/21.0
        qual.append(rnd(min(inf,clamp((span-0.04)/0.09))))
        world.append(normalizeHand(raw,0.0001)); hints.append(None)
    return {'pose':None,'hands':H,'world':world,'hints':hints,'positions':pos,'quality':qual}

def sampleFor(target):
    if target in POSES: return POSES[target]()
    if target in DUAL:
        a,b=DUAL[target]
        return featuresOf([shiftX(singleHand(RULES[a]),0.2), shiftX(singleHand(RULES[b]),-0.2)])
    return featuresOf([singleHand(RULES[target])])

_conn=[None]; _cookie=['']
def _open(): _conn[0]=http.client.HTTPSConnection(HOST,timeout=15)
def api(data=None):
    if _conn[0] is None: _open()
    body=None if data is None else json.dumps(data).encode()
    hdr={'User-Agent':UA,'Accept':'application/json','Connection':'keep-alive'}
    if _cookie[0]: hdr['Cookie']=_cookie[0]
    if data is not None: hdr['Content-Type']='application/json'
    for _ in range(2):
        try:
            _conn[0].request('GET' if data is None else 'POST','/api/run',body,hdr)
            r=_conn[0].getresponse(); raw=r.read()
            sc=r.getheader('Set-Cookie')
            if sc: _cookie[0]=sc.split(';')[0]
            return json.loads(raw.decode())
        except (http.client.HTTPException,OSError):
            _open()  # reconnect once and retry
    raise RuntimeError('request failed')

# Pre-generate the 6-frame payload for every possible target (deterministic),
# so no per-round compute jitter can eat into the ~3.9s round deadline.
SAMPLES={t:[sampleFor(t)]*6 for t in list(RULES)+list(DUAL)+list(POSES)}

def attempt():
    if not api().get('ok'): return None           # GET ready (also warms socket)
    data=api({'action':'start'})
    if not data.get('ok'): return None
    for _ in range(60):
        target=data['target']
        r=api({'action':'answer','token':data['token'],'samples':SAMPLES[target],'recoveryMs':0})
        if r.get('retry'): continue
        if r.get('won'): return r['flag']
        if not r.get('ok'): print('  lost at step',data['step'],target,'-',r.get('reason')); return None
        print('  step',data['step'],target,'OK')
        data=r
    return None

def run():
    api()  # warm up TLS/keep-alive before the timed run
    for n in range(1,9):
        print('attempt',n)
        flag=attempt()
        if flag: print('\n*** WON ***  FLAG =',flag); return flag
    print('no flag after retries')

if __name__=='__main__': run()
