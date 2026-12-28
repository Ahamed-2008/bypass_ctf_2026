# pretty-print a stage's puzzles: show.py stageN.json [maxchars]
import json,sys
R=json.load(open(sys.argv[1]))
for r in R:
    print('=====',r['record']);print(r['specification'])
    for o in r['observations']: print('--',o['name'],json.dumps(o.get('json',o))[:int(sys.argv[2]) if len(sys.argv)>2 else 3000])
