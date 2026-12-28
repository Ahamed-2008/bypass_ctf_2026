import json,sys
j=json.load(open(sys.argv[1]))
for i,c in enumerate(j['cases']):
    print('==== case',i,c['record']); print(c['specification'])
    for o in c['observations']:
        s=json.dumps(o.get('json')) if 'json' in o else ('base64 len %d'%len(o.get('base64','')) if 'base64' in o else json.dumps(o)[:300])
        print(' obs',o['name'], s[:int(sys.argv[2]) if len(sys.argv)>2 else 1500])