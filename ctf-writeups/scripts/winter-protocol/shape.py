import json,sys
def shp(v,d=0):
    if isinstance(v,dict): return '{'+', '.join(f'{k}: {shp(x,d+1)}' for k,x in v.items())+'}'
    if isinstance(v,list):
        if not v: return '[]'
        return f'[{len(v)}x {shp(v[0],d+1)}]'
    s=json.dumps(v); return s if len(s)<70 else s[:70]+'…'
j=json.load(open(sys.argv[1]))
for i,c in enumerate(j['cases']):
    if len(sys.argv)>2 and str(i) not in sys.argv[2].split(','): continue
    print('==== case',i,c['record']); print(c['specification'])
    for o in c['observations']:
        print(' obs',o['name'], shp(o.get('json')) if 'json' in o else 'base64 %d'%len(o.get('base64','')))