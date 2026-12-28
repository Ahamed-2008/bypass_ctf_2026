import json
m=json.load(open('x/machine.json'));W=m['wiring']
def enc(x,w):
    for k in m['letter_path']: x=(W[k][(x+w[k])%26]-w[k])%26
    return x
for r in json.load(open('x/short_records.json'))['records']:
    s=r['start_windows']
    for p,c,w in zip(r['plaintext'],r['ciphertext'],r['windows_after_each_press']):
        print(r['id'],enc(ord(p)-65,s)==ord(c)-65,enc(ord(p)-65,w)==ord(c)-65);s=w