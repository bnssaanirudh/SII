from __future__ import annotations
import sys,time,json,math
from pathlib import Path
import numpy as np,pandas as pd
from matched_simulator import BernoulliAction,simulate_binary_ladder,summarize_binary_runs,binary_kl,wilson_interval
ROOT=Path(__file__).resolve().parent
policies=['running_max','oracle','weak_only','fixed','current_evidence']
deltas=[.1,.05,.01,.001]; rows=[]
scenarios=[('archived_two_level',[(.7,.5),(.8,.2)],[.4],2500),('new_three_level',[(.65,.5),(.8,.2),(.9,.1)],[.3,.6],1500)]
start=time.monotonic()
for name,pairs,rhos,n in scenarios:
 acts=[BernoulliAction(a,b) for a,b in pairs];ds=[a.d0 for a in acts];cs=[a.c for a in acts]
 for delta in deltas:
  alphas=[delta**r for r in rhos];K=[binary_kl(1-delta,a) for a in alphas]+[binary_kl(1-delta,delta)]
  kb=np.maximum.accumulate(K);lb=float(np.dot(np.diff(np.r_[0,kb]),1/np.array(ds)))
  bounds=np.r_[0,np.log(1/np.array(alphas)),np.log(1/delta)];ub=float(sum((bounds[i+1]-bounds[i]+cs[i])/ds[i] for i in range(len(acts))))
  for pi,policy in enumerate(policies):
   for h in (0,1):
    seed=1000+int(1e6*delta)+10*h+pi if name=='archived_two_level' else 560000+int(1e6*delta)+10*h+pi
    df=simulate_binary_ladder(acts,alphas,delta,h,n_trials=n,seed=seed,policy=policy,max_steps=100000)
    sm=summarize_binary_runs(df)
    rec={'configuration':name,'delta':delta,'policy':policy,'true_h':h,'seed':seed,'n_trials':n,'max_steps':100000,'censored_count':int(df.censored.sum()),'horizon_boundary_hit_count':int(df.boundary_hit_at_horizon.sum()),'error_count':int(df.error.sum()),'error_rate':sm['error_rate'],'error_95_low':sm['error_ci_lo'],'error_95_high':sm['error_ci_hi'],'mean_tau_observed':sm['mean_tau'],'mean_tau_95_low':sm['mean_tau_ci_lo'],'mean_tau_95_high':sm['mean_tau_ci_hi'],'H0_gated_information_LB':lb if h==0 else math.nan,'H0_gated_explicit_UB':ub if policy=='running_max' and h==0 else math.nan,'rhos':str(rhos),'p0_p1_by_level':str(pairs)}
    for j in range(len(acts)-1):
     # Stage event is the signed likelihood crossing for running-max only.
     if policy=='running_max' and h==1:
      count=int(df[f'unlock_t{j+1}'].notna().sum());lo,hi=wilson_interval(count,n)
      rec.update({f'false_cert_stage_{j+1}_count':count,f'false_cert_stage_{j+1}_rate':count/n,f'false_cert_stage_{j+1}_95_low':lo,f'false_cert_stage_{j+1}_95_high':hi,f'false_cert_stage_{j+1}_target':alphas[j]})
     if policy=='running_max' and h==0:rec[f'legitimate_cert_stage_{j+1}_count']=int(df[f'unlock_t{j+1}'].notna().sum())
    rows.append(rec)
   print(name,delta,policy,'elapsed',round(time.monotonic()-start,1),flush=True)
  pd.DataFrame(rows).to_csv(ROOT/'REVIEWER5_MATCHED_BERNOULLI.csv',index=False)
  print('saved',len(rows),'rows',flush=True)
result=pd.DataFrame(rows)
hist=pd.read_csv(ROOT/'../historical/SII/results/audited_best/results/binary_main_benchmark.csv')
r=result[result.configuration=='archived_two_level'].merge(hist,on=['delta','policy','true_h'],suffixes=('','_archived'))
assert len(r)==40
for a,b in [('mean_tau_observed','mean_tau'),('error_rate','error_rate_archived')]:
 assert np.allclose(r[a],r[b],atol=0,rtol=0,equal_nan=True),(a,b,np.nanmax(abs(r[a]-r[b])))
assert (r.n_trials==r.n_trials_archived).all()
print('ARCHIVED_40_ROWS_EXACT', 'censored',int(r.censored_count.sum()),'boundary_at_horizon',int(r.horizon_boundary_hit_count.sum()),flush=True)
(ROOT/'REVIEWER5_RUN_METADATA.json').write_text(json.dumps({'scenarios':scenarios,'deltas':deltas,'policies':policies,'cap':100000,'archived_rows_exact':True,'total_rows':len(rows),'censor_total':int(result.censored_count.sum()),'duration_seconds':time.monotonic()-start},indent=2))
