exec(open('walk.py').read().split("if __name__")[0])
import collections
# source stats and trace
for i,(r,d,ws) in enumerate(zip(R,sgn,D)):
    if r[0] in('R11','R12','R13','R14','0','4') : print(r[0],r[1],' '.join('%2d%s'%(x,'*' if x in Es[j] else ' ') for j,x in enumerate(r[2])),r[3],'%d'%sum(r[2]),[(w[0],w[1]) for w in ws])