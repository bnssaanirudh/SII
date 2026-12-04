# Array revision reproducibility update

This directory accompanies the December 2026 revision of *Gated Sequential Learning: Certification Ladders for Binary Identification under Endogenous Experiment Availability*.

**Upload status: partial.** The summary artifacts below are copied from the submitted reproducibility supplement; the complete runner, notebooks, raw folds, historical data and additional checks are not yet mirrored here. The original repository contents are preserved.

Full supplement identity: `SUPPLEMENT_REPRODUCIBLE.zip`, 7,506,556 bytes, SHA-256 `0e50e240b4c680979faa4743ffab212bbc3332f549104ea0c096289a84160c67`. The local archive contains 740 entries; all 739 listed SHA-256 checksums verified. This is an integrity check, not a new experimental execution.

## Evidence
- `checks/EVIDENCE_RECONCILIATION.csv`: common-scale and policy-specific results, six policies and two nominal targets.
- `additional_checks/Supplementary_Table_S2_UCI_Reliability.csv`: calibration transfer and held-out reliability.
- `additional_checks/Supplementary_Table_S3_Subjects.csv`: subject-level rates, costs and descriptive intervals.
- `additional_checks/seed_outlier_40_replications.csv` and JSON: post-hoc seed sensitivity.
- `additional_checks/REVIEWER5_RUN_METADATA.json`: matched Bernoulli comparison design.
- `independent_rebuild/verification.txt`: archived independent rebuild summary.

The common-scale replay evaluates 56 ordered rotations of eight subjects; the recordings recur, so the replay streams are not independent participant replications. At nominal delta .01, directional gating has 904 failures in 56,000 replays (1.6143%), with mean cost 3.4474; reversible posterior has 367 failures (0.6554%), with cost 4.0529. The directional gate exceeds the nominal target. The known-likelihood guarantee does not apply to fitted scores. The manuscript's theoretical scope is the known-model binary setting.

The full supplement is needed to rerun these results; this directory is not a complete replication package.
