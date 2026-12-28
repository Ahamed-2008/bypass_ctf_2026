"""Black Pendulum: Phantom Clock"""
from lib import *
x=load()["sensor.json"];I=x["impulses"];T=len(I);S=[]
for d in range(x["divisors"][0],x["divisors"][1]+1):
    v=np.arange(x["final_velocity_bounds"][0],x["final_velocity_bounds"][1]+1);fv=v.copy();X=np.full_like(v,x["final_position"]);H=[None]*T
    for t in range(T-1,-1,-1):
        H[t]=X.copy();xp=X-v;v=v-I[t]+np.floor_divide(xp,d);X=np.clip(xp,-10**12,10**12);v=np.clip(v,-10**12,10**12)
    a,b=x["initial_x_bounds"];e,f=x["initial_v_bounds"]
    for i in np.nonzero((X>=a)&(X<=b)&(v>=e)&(v<=f))[0]:
        h=[int(q[i]) for q in H]
        for k in range(-3,4):
            for g in x["gain_options"]:
                B=Counter(z["sensor"]-g*h[z["tick"]+k] for z in x["readings"] if 0<=z["tick"]+k<T).most_common(1)[0]
                if B[1]>=len(x["readings"])-6 and abs(B[0])<=600:
                    bad=sorted(z["tick"] for z in x["readings"] if not(0<=z["tick"]+k<T) or z["sensor"]-g*h[z["tick"]+k]!=B[0])
                    S.append(f"{X[i]},{v[i]},{d},{fv[i]},{k},{g},{B[0]}|"+",".join(map(str,bad)))
print(S);assert len(S)==1;save(S[0])
