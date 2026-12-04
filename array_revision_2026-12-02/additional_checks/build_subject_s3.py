"""Regenerate descriptive per-subject supplement from saved common-scale summaries."""
from pathlib import Path
import pandas as pd
from scipy.stats import norm
import math

root=Path(__file__).resolve().parents[1]
summary=pd.read_csv(root/'PAPER_UCI_REAL/results/subject_summary.csv')
classwise=pd.read_csv(root/'PAPER_UCI_REAL/results/subject_classwise_summary.csv')
z=norm.ppf(.975)
def wilson(k,n):
 p=k/n; den=1+z*z/n
 center=(p+z*z/(2*n))/den
 half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
 return center-half,center+half
rows=[]
for delta in (.05,.01):
 for subject in range(1,9):
  cert=classwise[(classwise.analysis=='common')&(classwise.delta==delta)&
     (classwise.method=='directional_gated')&(classwise.test_subject==subject)&(classwise.true_class==6)].iloc[0]
  level5=int(round(cert.issued_cert_level_5_rate*3500));assert abs(level5/3500-cert.issued_cert_level_5_rate)<1e-12
  for method in ('directional_gated','reversible_posterior'):
   x=summary[(summary.analysis=='common')&(summary.delta==delta)&
      (summary.method==method)&(summary.test_subject==subject)].iloc[0]
   errors=int(round(x.failure_rate*7000));assert abs(errors/7000-x.failure_rate)<1e-12
   lo,hi=wilson(errors,7000)
   clo,chi=wilson(level5,3500)
   rows.append(dict(delta=delta,test_subject=subject,mode=method,n_failure_replays=7000,
    failure_count=errors,failure_rate=x.failure_rate,failure_wilson_lo=lo,failure_wilson_hi=hi,
    mean_cost=x.mean_total_cost,n_H1_replays=3500 if method=='directional_gated' else '',
    H1_level5_certificate_count=level5 if method=='directional_gated' else '',
    H1_level5_certificate_rate=cert.issued_cert_level_5_rate if method=='directional_gated' else '',
    H1_level5_wilson_lo=clo if method=='directional_gated' else '',
    H1_level5_wilson_hi=chi if method=='directional_gated' else ''))
out=Path(__file__).with_name('Supplementary_Table_S3_Subjects.csv')
pd.DataFrame(rows).to_csv(out,index=False)
print('S3 rows',len(rows),'mean directional failure by delta',pd.DataFrame(rows).query("mode=='directional_gated'").groupby('delta').failure_rate.mean().to_dict())
