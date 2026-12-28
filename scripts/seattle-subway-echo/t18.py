import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
# Stage 18 helper: extract training.wav / recording.wav samples to .npy
import json,base64,struct
import numpy as np
R=json.load(open(sys.argv[1]));o={x['name']:x for x in R[1]['observations']}
def wav(b):
    b=base64.b64decode(b);i=b.index(b'data');n=struct.unpack('<I',b[i+4:i+8])[0]
    return np.frombuffer(b[i+8:i+8+n],'<i2').astype(float)
np.save(sys.argv[2]+'T.npy',wav(o['training.wav']['base64']));np.save(sys.argv[2]+'X.npy',wav(o['recording.wav']['base64']))
