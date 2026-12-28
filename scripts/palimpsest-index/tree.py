import pickle, hashlib, struct, sys, zlib
exec(open(sys.argv[1]).read().split('# follow chain')[0].replace('sys.argv[1]',repr(sys.argv[2])))
paths=[]
def dfs(s,prev,acc):
    if s not in good: paths.append(acc); return
    for h,pl,m in good[s]:
        if h['prev']==prev: dfs(s+1,h['sha'],acc+[(h,pl)])
dfs(0,bytes(32),[])
print('paths',len(paths),[len(p) for p in paths][:20])
for p in paths:
    if len(p)<24: continue
    pls=[pl for h,pl in p]
    print([pl[:3] for pl in pls])
    D={}; N=[]
    for pl in pls:
        if pl[0:1]==b'D': D[pl[1]]=pl[3:3+pl[2]]
        else: N.append(pl)
    st=b''.join(D[k] for k in sorted(D))
    print('notations',N)
    try: print(zlib.decompress(st))
    except Exception as e: print('zlib err',e, st[:20])