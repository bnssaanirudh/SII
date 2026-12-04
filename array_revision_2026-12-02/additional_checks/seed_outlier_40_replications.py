"""Re-execute the archived H0, delta=.01 two-level gated cell.

Forty predeclared consecutive seeds 11000..11039, 2,500 trials each, plus
100,000 trajectories from seed 11000 using the same simulator and parameters.
This is a post hoc diagnostic and does not replace the theorem or raw outputs.
"""
from pathlib import Path
import sys, json, hashlib
import numpy as np
import pandas as pd
from scipy.stats import binomtest

root=Path(__file__).resolve().parents[1]
core=root/'historical/SII/code/src/gated_benchmarks.py'
sys.path.insert(0,str(core.parent))
from gated_benchmarks import BernoulliAction,simulate_binary_ladder,wilson_interval

actions=[BernoulliAction(.7,.5),BernoulliAction(.8,.2)]
delta=.01;alpha=delta**.4
out=Path(__file__).with_name('seed_outlier_40_replications.csv')
rows=[]
for seed in range(11000,11040):
 d=simulate_binary_ladder(actions,[alpha],delta,0,n_trials=2500,seed=seed,policy='running_max')
 rows.append(dict(seed=seed,n=len(d),errors=int(d.error.sum()),mean_tau=float(d.tau.mean()),cap_hits=int((d.tau>=100000).sum())))
 if len(rows)%10==0:
  print('completed',len(rows),'of 40',flush=True)
pd.DataFrame(rows).to_csv(out,index=False)
long=simulate_binary_ladder(actions,[alpha],delta,0,n_trials=100000,seed=11000,policy='running_max')
assert int(long.error.iloc[:2500].sum())==35
assert np.array_equal(long.error.iloc[:2500].values,simulate_binary_ladder(actions,[alpha],delta,0,n_trials=2500,seed=11000,policy='running_max').error.values)
counts=np.array([r['errors'] for r in rows]);total=int(counts.sum());rank=int(np.sum(counts>=counts[0]))
summary=dict(core_sha256=hashlib.sha256(core.read_bytes()).hexdigest(),seed_schedule='11000..11039',n_per_seed=2500,
              baseline_errors=int(counts[0]),baseline_upper_rank=rank,n_seeds=40,
              replicate_total_errors=total,replicate_total_n=100000,replicate_rate=total/100000,
              replicate_median_errors=float(np.median(counts)),replicate_max_errors=int(counts.max()),
              long_seed=11000,long_errors=int(long.error.sum()),long_n=len(long),
              long_rate=float(long.error.mean()),long_cap_hits=int((long.tau>=100000).sum()),
              long_first_2500_errors=int(long.error.iloc[:2500].sum()),
              pooled_wilson_95=list(map(float,wilson_interval(total,100000))),
              seed_11000_wilson_95=list(map(float,wilson_interval(35,2500))))
Path(__file__).with_name('seed_outlier_40_replications.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2),flush=True)
