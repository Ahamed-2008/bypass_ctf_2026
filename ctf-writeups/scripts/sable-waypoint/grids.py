from PIL import Image
import numpy as np, collections, pickle
im=np.array(Image.open('orig.png').convert('RGB')).astype(int)
PAL=[(180,202,172),(171,165,190),(218,175,155),(158,190,200),(189,199,220),(218,201,160),(155,188,167)]
def cellcolor(block):
    c=collections.Counter(tuple(p) for p in block.reshape(-1,3))
    for col,_ in c.most_common():
        if col in PAL: return PAL.index(col)
    return -1
A=np.array([[cellcolor(im[90+r*10:100+r*10,35+c*10:45+c*10]) for c in range(96)] for r in range(96)])
print('atlas unknown',(A<0).sum())
plates={}
for name,(x0,y0) in zip('ABCDEF',[(1020,112),(1308,112),(1596,112),(1020,438),(1308,438),(1596,438)]):
    plates[name]=np.array([[cellcolor(im[y0+r*25+3:y0+r*25+22,x0+c*25+3:x0+c*25+22]) for c in range(11)] for r in range(11)])
res={}
for n,P in plates.items():
    best=[]
    for rot in range(4):
        Q=np.rot90(P,rot)
        for r in range(86):
            for c in range(86):
                W=A[r:r+11,c:c+11]; m=(Q>=0)
                mis=((W!=Q)&m).sum(); best.append((mis,rot,r,c))
    best.sort(); print(n,best[:3]); res[n]=best[0]
pickle.dump((A,plates,res),open('grids.pkl','wb'))