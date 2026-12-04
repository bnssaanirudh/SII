"""Usage: python verify_trials.py ARCHIVED_RUN OUTPUT [FRESH_PAPER_RUN]."""
from pathlib import Path
import sys,csv,hashlib,json
import numpy as np
import pandas as pd
root,dest=map(Path,sys.argv[1:3]);dest.mkdir(exist_ok=True,parents=True)
fresh=Path(sys.argv[3]) if len(sys.argv)>3 else None
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
cfg=json.loads((root/'RUN_CONFIG.json').read_text())
assert len({(f['test_subject'],f['cal_subject']) for f in cfg['folds']})==56
for f in cfg['folds']:
 assert set(f['train_subjects'])==set(range(1,9))-{f['test_subject'],f['cal_subject']} and f['test_subject']!=f['cal_subject']
manifest=pd.read_csv(root/'SHA256_MANIFEST.csv');bad=[]
for r in manifest.itertuples():
 p=root/r.path
 if sha(p)!=r.sha256:
  b=p.read_bytes()
  assert r.path=='run_log.txt' and hashlib.sha256(b[:r.bytes]).hexdigest()==r.sha256
  bad.append([r.path,r.bytes,len(b),b[r.bytes:].decode()])
pd.DataFrame(bad,columns=['path','original_bytes','final_bytes','appended_text']).to_csv(dest/'log_append.csv',index=False)
rows=[];comparisons=[];cal=[]
for p in sorted(root.glob('completed_tasks/*/DONE.json')):
 m=json.loads(p.read_text())
 assert all(sha(p.parent/k)==v for k,v in m['sha256'].items())
 tr=p.parent/'test_trials.csv.gz';t=pd.read_csv(tr)
 if fresh:
  other=pd.read_csv(fresh/tr.relative_to(root));same=(t.eq(other)|(t.isna()&other.isna())).all(axis=1)
  comparisons.append([p.parent.name,len(t),int((~same).sum())])
 stages=t[[f'n_sample_level_{i}' for i in range(1,6)]].to_numpy()
 assert (stages.sum(1)==t.tau_observed).all() and (stages@np.arange(1,6)==t.total_cost).all()
 assert ((t.capped.eq(1)|t.pred.ne(t.true))==t.failure).all() and t.terminal_error.isna().equals(t.capped.astype(bool))
 key=['analysis','method','true','rep'];assert not t.duplicated(key).any()
 assert len(t)==12000
 g=t.groupby(['analysis','method','delta','test_subject','fold_id','true'])
 cols=['issued_cert_level_'+str(i) for i in range(2,6)]
 a=g[['failure','capped','total_cost','tau_observed']+cols].sum().assign(n=g.size()).reset_index();rows.append(a)
 s=t.groupby(['analysis','method']).agg(failures=('failure','sum'),mean_sensor_cost=('total_cost','mean'),cap_rate=('capped','mean'),mean_tau_observed=('tau_observed','mean'))
 e=pd.read_csv(p.parent/'fold_summary.csv').set_index(['analysis','method']).sort_index();np.testing.assert_allclose(s,e[s.columns])
 cal.append(e.reset_index().query("analysis=='common' and method=='directional_gated'"))
a=pd.concat(rows);assert a.n.sum()==1344000
a.to_csv(dest/'class_fold_totals.csv',index=False)
group=['analysis','delta','method']
m=a.groupby(group).sum(numeric_only=True);m['failure_rate']=m.failure/m.n;m['mean_sensor_cost']=m.total_cost/m.n
m[['n','failure','capped','failure_rate','mean_sensor_cost']].to_csv(dest/'EVIDENCE_RECONCILIATION.csv')
s=a.groupby(group+['test_subject']).sum(numeric_only=True);s['error']=s.failure/s.n;s['cost']=s.total_cost/s.n
pairs=pd.read_csv(root/'results/paired_subject_differences.csv')
def boot(x,seed):
 idx=np.random.default_rng(seed).integers(0,8,(10000,8));return np.quantile(x[idx].mean(1),[.025,.975])
for r in pairs.itertuples():
 h=s.loc[(r.analysis,r.delta)];u=h.loc['directional_gated']-h.loc[r.comparator];seed=cfg['seed']+int(1000*r.delta)
 np.testing.assert_allclose([u.cost.mean(),*boot(u.cost.values,seed+7),u.error.mean(),*boot(u.error.values,seed+8)],[r.directional_minus_comparator_cost,r.cost_diff_ci_lo,r.cost_diff_ci_hi,r.directional_minus_comparator_failure,r.failure_diff_ci_lo,r.failure_diff_ci_hi])
pairs.to_csv(dest/'verified_paired_intervals.csv',index=False)
pd.concat(cal).groupby('delta')[['calibration_pooled_pass','calibration_classwise_pass']].sum().to_csv(dest/'calibration.csv')
if fresh:pd.DataFrame(comparisons,columns=['task','records','rows_with_any_difference']).to_csv(dest/'fresh_run_comparison.csv',index=False)
print(len(rows),'tasks;',len(pairs),'paired intervals;',len(manifest),'hashes;',bad[0][:3],'; fresh differing rows',sum(v[2] for v in comparisons))
