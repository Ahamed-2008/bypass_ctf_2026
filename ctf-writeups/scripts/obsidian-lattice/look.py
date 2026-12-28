import json,sys
d=json.load(open(sys.argv[1]))
def show(v,p='',dep=0):
    if isinstance(v,dict):
        print('  '*dep+p,'dict',len(v))
        for i,(k,x) in enumerate(v.items()):
            if i>=25:print('  '*dep+'  ...');break
            show(x,str(k),dep+1)
    elif isinstance(v,list):
        print('  '*dep+p,'list',len(v),(str(v)[:200] if v and not isinstance(v[0],(dict,list)) else ''))
        if v and isinstance(v[0],(dict,list)):
            for x in v[:2]:show(x,'[]',dep+1)
    else:
        s=str(v);print('  '*dep+p,type(v).__name__,len(s),s[:600])
show(d)