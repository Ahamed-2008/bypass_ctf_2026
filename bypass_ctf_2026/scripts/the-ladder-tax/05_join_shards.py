# Join the two verified shards into the JSON spec.
import json
o=open('work/LDR0','rb').read()+open('work/LDR1','rb').read()
json.loads(o)
open('work/j.json','wb').write(o);print(o.decode())
