"""Run with Python, pandas and NumPy. Arguments: extracted supplement and output directory."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

def check(supplement, output):
    tasks = supplement / "PAPER_UCI_REAL" / "completed_tasks"
    output.mkdir(parents=True, exist_ok=True)
    groups = []
    matched = []
    for file in sorted(tasks.glob("*/test_trials.csv.gz")):
        trials = pd.read_csv(file)
        data = trials.loc[trials.analysis.eq("common")]
        counts = data[[f"n_sample_level_{level}" for level in range(1,6)]].to_numpy()
        assert np.array_equal(counts.sum(axis=1), data.tau_observed)
        assert np.array_equal(counts @ np.arange(1,6), data.total_cost)
        assert np.array_equal(((counts>0)*np.arange(1,6)).max(axis=1), data.last_sampled_level)
        a = data[data.method.eq("directional_gated")].set_index(["true","rep"]).sort_index()
        b = data[data.method.eq("reversible_posterior")].set_index(["true","rep"]).sort_index()
        assert a.index.is_unique and a.index.equals(b.index) and len(a)==1000
        target, subject = a.iloc[0][["delta","test_subject"]]
        fold = data.fold_id.iloc[0]
        c = pd.read_csv(file.parent / "calibration_paths.csv.gz").query("analysis=='common'").iloc[-1]
        for truth, part in a.groupby(level="true"):
            groups.append(dict(delta=target,subject=subject,fold=fold,truth=truth,
                               screen_pass=c.pooled_pass, failures=part.failure.sum(),n=len(part)))
        matched.append(dict(delta=target,subject=subject,fold=fold,cost=(a.total_cost-b.total_cost).mean(),
                            failure_pp=100*(a.failure-b.failure).mean(),only_directional=int(((a.failure==1)&(b.failure==0)).sum()),
                            only_reversible=int(((a.failure==0)&(b.failure==1)).sum()),both=int(((a.failure==1)&(b.failure==1)).sum())))
    assert len(matched)==112
    folds=pd.DataFrame(matched)
    folds.to_csv(output/'paired_folds.csv',index=False)
    people=folds.groupby(['delta','subject'])[['cost','failure_pp']].mean()
    people.to_csv(output/'subject_differences.csv')
    loo=[]
    for delta, group in people.groupby(level=0):
        for subject in group.index.get_level_values(1):
            remaining=group.drop((delta,subject))
            loo.append(dict(delta=delta,excluded_test_subject=subject,**remaining.mean().to_dict()))
    pd.DataFrame(loo).to_csv(output/'omit_one_subject.csv',index=False)
    group=pd.DataFrame(groups)
    held=group.groupby(['delta','fold','screen_pass']).sum(numeric_only=True)
    held['above_target']=held.failures/held.n>held.index.get_level_values('delta')
    held.reset_index().groupby(['delta','screen_pass']).agg(folds=('fold','count'),above_target=('above_target','sum'), failures=('failures','sum'),n=('n','sum')).to_csv(output/'screen_transfer.csv')
    print(folds.groupby('delta')[['only_directional','only_reversible','both']].sum())
    print(people)
    print(pd.DataFrame(loo).groupby('delta')[['cost','failure_pp']].agg(['min','max']))
if __name__=='__main__':
    check(Path(sys.argv[1]), Path(sys.argv[2]))
