import json
m=json.load(open('x/machine.json'))
for w in m['wiring']: print(*w)
print(*m['letter_path'])
S=json.load(open('x/samples.json'))['messages'];print(len(S))
for s in S:
    print(len(s['plaintext']),len(s['word_lengths']),*s['word_lengths']);print(*s['start_windows'])
    print(*[ord(c)-65 for c in s['plaintext']]);print(*[ord(c)-65 for c in s['ciphertext']])
    for w in s['word_end_windows']: print(*w)