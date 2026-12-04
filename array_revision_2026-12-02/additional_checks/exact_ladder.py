"""Finite-state absorbing-chain check for a two-level exact binary model."""
from itertools import product
from math import exp,log
import csv,sys
import numpy as np
from scipy.linalg import solve


def kl(p,q):
    return p*log(p/q)+(1-p)*log((1-p)/(1-q))

def laws(pair):
    u,v=pair
    p1=(1-exp(-v))/(exp(u)-exp(-v))
    return exp(u)*p1,p1

def check(A,B,w,s,H):
    # Choose Bernoulli laws with signed log-ratio increments +u and -v.
    states=[(0,x) for x in range(1-A,B)]+[(1,x) for x in range(1-A,A)]
    pos={st:i for i,st in enumerate(states)}
    matrix=np.eye(len(states))
    rhs=np.zeros((len(states),4));rhs[:,0]=1
    for i,(level,x) in enumerate(states):
        pair=[w,s][level]
        up=laws(pair)[H]
        for step,p in [(pair[0],up),(-pair[1],1-up)]:
            y=x+step
            issued=level==0 and y>=B
            rhs[i,2]+=p*issued
            rhs[i,3]+=p*(issued and y>=A)
            if abs(y)>=A:
                rhs[i,1]+=p*((y<0) if H==0 else (y>0))
            else:
                matrix[i,pos[(int(bool(level or issued)),y)]]-=p
    return solve(matrix,rhs)[pos[(0,0)]]

def run(path):
    rows=[]
    for A in (3,5,8):
        for B,w,s in product(range(1,A),((1,1),(2,1),(1,2)),((2,2),(3,2),(2,3))):
            d=lambda pair:kl(*laws(pair))
            rev=lambda pair:kl(*reversed(laws(pair)))
            assert d(s)>=d(w)
            delta,alpha=exp(-A),exp(-B)
            k=kl(1-delta,alpha); f=kl(1-delta,delta)
            lower=k/d(w)+max(0,f-k)/d(s)
            for H in (0,1):
                tau,err,issued,simultaneous=check(A,B,w,s,H)
                upper=(B+max(w))/d(w)+(A-B+max(s))/d(s) if H==0 else (A+max(*w,*s))/min(rev(w),rev(s))
                assert tau<=upper+1e-9 and err<=delta+1e-9
                assert (issued>=1-delta-1e-9 and tau>=lower-1e-9) if H==0 else issued<=alpha+1e-9
                rows.append([A,B,w,s,H,tau,err,issued,simultaneous,lower if H==0 else '',upper])
    with open(path,'w',newline='') as out:
        writer=csv.writer(out);writer.writerow(['A','B','weak_step','strong_step','H','mean_tau','wrong_terminal','certificate','first_certificate_at_terminal','lower_H0','upper']);writer.writerows(rows)
    print(len(rows),'model-law checks;',sum(r[8]>1e-12 for r in rows),'with simultaneous first issuance and termination')
if __name__=='__main__':run(sys.argv[1])
