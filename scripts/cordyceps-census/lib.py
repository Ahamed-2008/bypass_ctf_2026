"""Shared helpers for the solvers: record access, hash check, linear algebra mod p and over GF(2)."""
import base64, hashlib, itertools, json, os, random, struct, sys, zlib
import numpy as np
from collections import Counter, defaultdict

FILES, ANSWER = [], []          # set by solve_archive.py before each solver runs

def load(): return {f["name"]: f.get("json", f) for f in FILES}
def raw():
    return {f["name"]: base64.b64decode(f["base64"]) if "base64" in f else f.get("text", f.get("json"))
            for f in FILES}
def save(a): ANSWER.append(a)
def put(a, h=None):
    if h and not chk(a, h): return False
    save(a); return True

def chk(s,h):
    ok=hashlib.sha256(s.encode()).hexdigest()==h;print("HASH",ok);return ok
def solve_mod(A,b,p):
    """square/overdetermined; returns solution or None"""
    M=np.concatenate([np.array(A,dtype=np.int64)%p,np.array(b,dtype=np.int64).reshape(-1,1)%p],1);n=M.shape[1]-1;r=0
    for c in range(n):
        nz=np.nonzero(M[r:,c])[0]
        if len(nz)==0:return None
        k=r+nz[0]
        if k!=r:M[[r,k]]=M[[k,r]]
        M[r]=M[r]*pow(int(M[r,c]),-1,p)%p
        f=M[:,c].copy();f[r]=0
        M=(M-np.outer(f,M[r]))%p;r+=1
    return M[:n,n]
def ransac(A,b,p,good,tries=200000,seed=1):
    A=np.array(A,dtype=np.int64)%p;b=np.array(b,dtype=np.int64)%p;rg=np.random.default_rng(seed);n=A.shape[1]
    for t in range(tries):
        ix=rg.choice(len(A),n,replace=False);x=solve_mod(A[ix],b[ix],p)
        if x is None:continue
        g=int((A@x%p==b).sum())
        if g>=good:print("ransac",t,g,len(A));return x
def gf2(rows,nv):
    """rows: ints with bit nv = rhs. returns (sol or None, rank)"""
    B={}
    for r in rows:
        for b in B:
            if r>>b&1:r^=B[b]
        low=r&((1<<nv)-1)
        if not low:
            if r:return None,len(B)
            continue
        p=low.bit_length()-1
        for b in B:
            if B[b]>>p&1:B[b]^=r
        B[p]=r
    return sum((B[p]>>nv&1)<<p for p in B),len(B)
