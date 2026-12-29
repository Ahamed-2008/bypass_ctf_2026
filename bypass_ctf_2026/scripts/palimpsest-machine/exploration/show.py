import json
m=json.load(open('x/machine.json'))
for k,v in m.items():
    if 'wiring' not in k: print(k,v)