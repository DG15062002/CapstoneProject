# Capstone Project

The supplied brief covers **Part A: Ingest, Validate and Clean**, **Part B: Relational Layer and SQL Answers**, and **Part C: Statistical Analysis and Charts**. Parts D–E are not included.

## Part A — Ingest, Validate and Clean

### How to run

From the project root, activate the Python 3.12 virtual environment, then run:

```sh
python3 -m pip install -r requirements.txt
unset CARE_API_TOKEN
python3 generate_data.py
python3 part_a_ingest.py
python3 part_a_clean.py
```

### Validation

Check the generated reports and clean outputs against the Part A acceptance criteria. The clean files should contain 2,388 subscribers and 3,568 tickets; the validation report should show zero clean-schema violations; and the two cleaning-run SHA-256 hashes should match.

### A-1. Audit findings

The three most consequential findings are the 1,136 raw contract values that violate the allowed labels, the 90 missing tenure values, and the 60 missing monthly charges. Unnormalized contract labels would split the same contract type into multiple categories, distorting its relationship with churn. Missing tenure and monthly charges would weaken the model’s ability to learn how subscriber tenure and price relate to churn.

### A-2. Imputation trade-off

I used the plan median to impute `monthly_charges_inr`, which had an MAE of INR 50.25 per subscriber. Using the global mean (MAE INR 194.38) instead would cost an additional INR 144.13 per subscriber in average absolute error; using the global median (MAE INR 187.15) would cost an additional INR 136.90. A global median could be preferable for a plan with very few observed charges, where its plan-specific median may be unstable.

## Part B — Relational Layer and SQL Answers

### How to run

Run these commands from the project root in the activated Python 3.12 virtual environment:

```sh
python3 build_db.py
python3 run_queries.py
cp outputs/sql_q09_features.csv outputs/subscriber_features.csv
python3 part_b_reconcile.py
```

### Validation

Check the Part B reports and query outputs against the acceptance criteria. The database counts should be plans 8, subscribers 2,388, agents 30, tickets 3,568, and monthly usage 14,328. All five constraint tests should raise the required integrity errors; the defaults test should record `country=India;support_calls_30d=0`; q01’s unpaged count should be 31; and all six SQL reconciliation rows should show `match=true`. Confirm that `outputs/subscriber_features.csv` has 2,388 rows in subscriber ID order and that the required q01–q09 values match the brief.

### B-1. Trade-off

For a nightly job on 100 million rows, I would choose DuckDB for q07 and q08 because these analytical queries use window functions. On this small dataset, q07 took 0.0093 seconds in SQLite, 0.0044 seconds in pandas, and 0.0874 seconds in DuckDB; q08 took 0.0362 seconds in SQLite, 0.0399 seconds in pandas, and 0.0126 seconds in DuckDB. These small-table timings are informational and do not establish which engine will be fastest at 100 million rows.

For q05, `UNION ALL` returns **1,501** rows because it keeps subscribers who appear in both sets twice. `UNION` returns **1,261** distinct subscribers. Use `UNION ALL` when duplicates represent separate records that should be retained; use `UNION` when the result should contain each subscriber once.

### B-2. Constraint trade-offs

- `fk_unknown_plan`: The foreign key prevented a subscriber from referencing a plan that does not exist. Without it, plan summaries could omit or misclassify the subscriber.
- `pk_duplicate`: The primary key prevented a second row with subscriber ID `S0001`. Without it, joins and counts could duplicate that subscriber.
- `unique_phone`: The unique constraint prevented two subscriber records from sharing a phone number. Without it, phone-based contact or identity matching could reach the wrong account.
- `not_null_name`: The `NOT NULL` constraint prevented a subscriber from being stored without a name. Without it, reports and support workflows could contain an unidentified subscriber.
- `fk_unknown_subscriber`: The foreign key prevented a ticket from referencing subscriber `S9999`, which does not exist. Without it, ticket metrics could include an orphan ticket that cannot be joined to a subscriber.

## Part C — Statistical Analysis and Charts

### How to run

From the project root in the activated `.venv312` environment, run:

```sh
python3 -m pip install -r requirements.txt
python3 part_c_stats.py
set -o pipefail
python3 -m pytest -q tests/test_charts.py 2>&1 | tee outputs/pytest_charts.txt
```

The chart functions return Matplotlib figures and do not save rendered images. The tests use the Agg backend and close every figure.

### Validation

Check the output files against the Part C acceptance criteria:

```sh
cat outputs/descriptives.csv
cat outputs/outliers.csv
cat outputs/sampling.csv
cat outputs/clt.json
cat outputs/hypothesis_tests.csv
cat outputs/confidence_intervals.csv
cat outputs/error_rates.csv
cat outputs/pytest_charts.txt
```

The descriptive count should be 3,492. The IQR outlier counts should be 254, 160, and 34; the z-score count should be 64. Confirm the sampling, CLT, hypothesis-test, confidence-interval, and error-rate results meet the specified bands. The pytest log should report all three tests passed. No rendered chart image should be committed.

### C-1. Hypothesis tests

- **T1:** H0: mean closed-ticket resolution time is 24 hours; H1: it is different from 24 hours. A one-sample t-test fits one sample compared with a fixed target; we reject H0, so the average is not 24 hours.
- **T2:** H0: weekday and weekend mean resolution times are equal; H1: they differ. A two-sample t-test fits two independent groups; we fail to reject H0, so this study does not show a weekday/weekend difference.
- **T3:** H0: agents’ mean `hours_before - hours_after` is zero; H1: it is not zero. A paired t-test fits measurements on the same 30 agents before and after; we reject H0, so the average before/after difference is not zero.
- **T4:** H0: the four metro cities have equal mean closed-ticket resolution times; H1: at least one city mean differs. One-way ANOVA compares more than two independent group means; we reject H0, so average resolution time differs across at least one metro city.
- **T5:** H0: ticket channel mix is independent of metro city; H1: channel mix depends on city. A chi-square test of independence fits counts in a city-by-channel table; we reject H0, so channel mix varies by metro city.

### C-2. Error rates and sample size

At a true mean of 24 hours, the measured Type I error rate was **0.0685** with 40 tickets and **0.0555** with 160 tickets. At a true mean of 28 hours, power (1 − Type II error rate) was **0.26** with 40 tickets and **0.8915** with 160 tickets. Moving from 40 to 160 tickets means reviewing **120 extra tickets per study**; it raises power substantially in this simulation.

### C-3. Chart choices

- **Metro city bar chart:** For care managers comparing typical resolution time across four metro cities. It shows mean resolution time from about 23.5 hours in Bengaluru to about 30.1 hours in Hyderabad. Bars suit a direct comparison of category means and start at zero.
- **Resolution-time histogram:** For operations staff inspecting the distribution of closed-ticket resolution times. The median is about 21.9 hours, with a long right tail. A histogram shows the shape and spread of a continuous measure.
- **Feature correlation heatmap:** For the analytics team reviewing relationships among the numeric subscriber features. It displays the pairwise correlations among the numeric columns in the feature table. A heatmap makes the full correlation matrix easy to scan for stronger positive and negative relationships.

### C-4. Outlier-review rule

I would use the 1.5×IQR rule to send **160** unusually slow tickets for manual review. The stricter 3×IQR rule sends only **34**, reducing review effort but missing 126 tickets flagged by the 1.5× rule. The looser 1×IQR rule sends **254**, adding 94 more tickets to review and increasing workload; it may catch more moderately slow cases.

## Part D — Churn Model, Leakage Check and Outreach Threshold

### How to run

From the project root in the activated `.venv312` environment, first install the Part D dependencies and then run the model script:

```sh
python3 -m pip install -r requirements.txt
python3 part_d_model.py
```

The script reads `outputs/subscriber_features.csv` in file order and writes the Part D model, leakage, threshold, coefficient, and score outputs under `outputs/`.

### Validation

Check these outputs against the Part D brief:

- `split_and_baseline.json`: train/test rows are 1,910/478; churners are 265/66; lazy accuracy is 0.8619 (±0.0001) and recall is 0; SMOTE counts are 3,290 rows and 1,645 churners.
- `leakage_scan.csv`: exactly 11 rows. `retention_offer_declined` (0.923) and `cancellation_reason` (1.000) are flagged; all nine clean features are below 0.90 and within ±0.005 of the reference AUCs.
- `leakage_model_comparison.csv`: clean test AUC is 0.84–0.88; with-leaks AUC is at least 0.99; for the leaked model, the largest absolute coefficient is at least 10× the median absolute value of the other coefficients.
- `model_comparison.csv`: exactly 16 rows; means for F1, AUC, and training accuracy match the brief within ±0.02. Logistic regression has the highest mean CV AUC. `cv_auc_low` and `cv_auc_high` are the mean minus/plus two sample standard deviations. Unlimited trees and larger forests should have training accuracy at least 0.98 while CV accuracy is at most 0.90.
- `imbalance_comparison.csv`: metrics match within ±0.02. Class weighting has recall above 0.60 and at least 0.25 above the uncorrected model; uncorrected accuracy exceeds class-weighted accuracy.
- `threshold_table.csv` has 13 rows; at threshold 0.30, TP/FP/FN are 37/33/29 (±1), net value is INR 27,160 (±1,500), and every net value follows the stated formula. `chosen_threshold.json` has a net-value threshold from 0.25 to 0.35; the F1-optimal threshold is 0.25 or 0.30. Recomputing the same rows with contact cost INR 1,000 moves the best threshold to 0.70 or beyond the grid.
- `lr_coefficients.csv` has 12 rows. Tenure, autopay, usage change, one-year contract, and two-year contract coefficients are negative; monthly charges, support calls, and ticket count are positive.
- `churn_scores.csv` has 2,388 rows. `churn_scores_summary.json` has OOF AUC 0.85–0.89; with threshold 0.30, High/Medium/Low row counts are 352/260/1,776 (±15), High churn rate is at least 0.50, and Low churn rate is at most 0.08.

### D-1. Leakage check

`retention_offer_declined` and `cancellation_reason` are leakage candidates: they record actions or outcomes associated with retention or cancellation that may only become known after the moment when the model is meant to predict churn. In production, require every feature to have an availability timestamp no later than the prediction timestamp, and flag columns whose data is populated only after that point.

### D-2. Model choice

I would ship logistic regression: its mean cross-validated AUC is 0.878, with a mean ± 2 SD range of 0.823–0.934, and its mean F1 is 0.545. Its training accuracy (0.902) is close to its cross-validated accuracy (0.898), suggesting a small train-to-validation gap. I would reject the unlimited entropy tree (AUC 0.671, range 0.649–0.692; training accuracy 1.000 versus cross-validated accuracy 0.842) because it fits the training folds perfectly but generalizes much less well. I would also reject 3-neighbor KNN (AUC 0.735, range 0.661–0.810; F1 0.382) because its validation results are substantially weaker than logistic regression. Logistic regression is less flexible for nonlinear patterns, and its mean fit time (0.0056 seconds) is slightly longer than 3-neighbor KNN (0.0042 seconds), but both are fast here; the small train-to-validation gap lowers its measured overfitting risk.

### D-3. Imbalance trade-off

For a retention call list, I would ship the class-weighted logistic model because recall rises from 0.348 without correction to 0.758 with class weighting. That means the model catches more churners, at the cost of lower accuracy (0.791 instead of 0.885) and lower precision (0.373 instead of 0.657), so more contacted subscribers will not churn.

### D-4. Outreach threshold

The net-value threshold is 0.30, worth about INR 27,160 on the 478 test subscribers. The F1-optimal threshold is 0.25; its net value is about INR 26,700, so choosing it loses about INR 460 against the net-value threshold. If contact cost doubles to INR 1,000, recomputing the same 13 thresholds moves the best choice to 0.70, the highest threshold tested (or beyond the grid if the maximum lies above 0.70).

### D-5. Coefficients

The positive coefficient for `monthly_charges_inr` (about 0.90) supports reviewing high-charge accounts for retention outreach, while the negative coefficient for `usage_change_pct` (about −0.94) suggests that lower recent usage is associated with higher predicted churn, so a usage drop could trigger a check-in. These are associations in this fitted model; the coefficients do not prove that changing price or usage will cause churn to change.
