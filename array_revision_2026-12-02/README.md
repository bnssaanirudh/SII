# Gated Sequential Learning — Array revision reproducibility files

This directory accompanies the December 2026 revision of *Gated Sequential Learning: Certification Ladders for Binary Identification under Endogenous Experiment Availability*. The original benchmark repository remains intact.

## Scope

This is the selected revision-code and results mirror, not the entire journal supplement. The original corrected standalone runner, saved UCI configuration and environment, QC record, all three supplementary tables, macro results, subject-cluster paired intervals, seed sensitivity evidence, matched Bernoulli code and audit scripts are included. Original simulator and baseline dependencies are pinned to the exact archived bytes where required by relative paths.

The complete accompanying journal supplement, `SUPPLEMENT_REPRODUCIBLE.zip`, is 7,506,556 bytes with SHA-256 `0e50e240b4c680979faa4743ffab212bbc3332f549104ea0c096289a84160c67`. It has 740 entries and 739 recorded file checksums. The full archive (including the 112 raw task records, notebook equivalent, historical artifacts, archived subject summaries, full task manifests and logs) has not been mirrored here. Use the original submitted supplement for exact archived-trial verification. No private journal correspondence is included.

## Run the revised UCI experiments

Use Python 3.13.16 with numpy 2.4.6, pandas 2.2.3, scikit-learn 1.6.1 and matplotlib 3.10.0, as recorded in PAPER_UCI_REAL/ENVIRONMENT.json. SciPy is additionally needed for the known-model and seed checks.

Run in a separate clean working directory:

    GSL_RUN_MODE=SELFTEST python /path/to/GSL_Standalone_runner_source.py
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 GSL_RUN_MODE=PAPER python /path/to/GSL_Standalone_runner_source.py

SELFTEST exercises synthetic in-memory assertions, not publication experiments. PAPER obtains the official UCI Daily and Sports Activities archive, DOI 10.24432/C5C59F. The verified official ZIP is 170,800,010 bytes with SHA-256 f42ad7744ecf14151c9fa3a86dfb5b24de9d7cb7ffe956ef5de242983459c77e. The standalone runner accepts an official local ZIP through its UCI_ZIP_PATH setting. PAPER runs 56 ordered rotations and two targets, with outputs under GSL_Array_Standalone_Run/PAPER_UCI_REAL.

To compare with the exact submitted archive, extract the full supplement and run:

    python verify_trials.py /path/to/supplement/PAPER_UCI_REAL verification_output /path/to/fresh/PAPER_UCI_REAL
    python additional_checks/red_team_check.py /path/to/supplement regenerated_checks

The S3 generation script requires the full supplement's archived subject and subject-classwise summaries; these are also produced by the standalone runner. Run scripts in a working copy to avoid overwriting archived CSVs.

## Known-model checks

From a disposable copy of this revision folder:

    python additional_checks/run_reviewer5.py
    python additional_checks/seed_outlier_40_replications.py
    python additional_checks/exact_ladder.py exact_ladder.csv

These scripts use the pinned historical simulator or its censoring-aware derivative and regenerate their own outputs. S1 is the original 80-cell matched Bernoulli result, S2 the UCI calibration-transfer summary and S3 the held-out subject summary.

## Interpretation

The corrected UCI experiments use fitted likelihoods and 8 distinct held-out people, not 56 independent people. Common-scale and policy-specific analyses reuse paths. At nominal delta=.01, directional gating has 904/56,000 failures (1.6143%) and mean cost 3.4474, whereas reversible posterior has 367/56,000 failures (0.6554%) and mean cost 4.0529. The directional policy exceeds the nominal target. Exact-model martingale guarantees do not transfer to fitted scores.

This update preserves the archived files byte-for-byte and is not a new experiment, new theoretical result or claim of journal acceptance.
