# S3 · Held-out-subject distributions

`Supplementary_Table_S3_Subjects.csv` was derived without rerunning the fitted model. `build_subject_s3.py` regenerates it from the saved common-scale `subject_summary.csv` and `subject_classwise_summary.csv` after extracting this supplement.

For each of eight test subjects and each nominal target, seven rotations provide 7,000 terminal decision streams per policy (3,500 per class). The directional H=1 level-5 certificate rate uses the 3,500 H=1 streams; reversible posterior has no comparable permanent-certificate event, so its certificate columns are blank. The rate and mean cost are archived subject means. The two-sided 95% Wilson intervals treat replay streams as Bernoulli observations only for a descriptive path-level uncertainty summary. Recordings and subjects recur across rotations, so these intervals are **not** independent-subject population intervals or evidence of calibrated guarantees. There are only eight people. The primary paired subject-cluster intervals remain in manuscript Table 16.

At nominal delta=.01, subject 8 has 531/7,000 directional failures and 768/3,500 H=1 level-5 certificates. At delta=.05 it has 736/7,000 directional failures and 917/3,500 H=1 level-5 certificates. The subject means reproduce the macro directional failures 1.6143% and 2.4429% (equal subject weighting).
