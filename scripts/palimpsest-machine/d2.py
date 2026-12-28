import json
m=json.load(open('x/machine.json'))
print(open('data.txt').read().strip())
for e in m['engage']: print(len(e),*e)