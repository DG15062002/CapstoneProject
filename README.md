The supplied brief covers **Part A: Ingest, Validate and Clean** and **Part B: Relational Layer and SQL Answers**. Parts C–E are not included.

### **A-1. Audit findings**

The three most consequential findings are the 1,136 raw contract values that violate the allowed labels, the 90 missing tenure values, and the 60 missing monthly charges. Unnormalized contract labels would split the same contract type into multiple categories, distorting its relationship with churn. Missing tenure and monthly charges would weaken the model’s ability to learn how subscriber tenure and price relate to churn.

### **A-2. Imputation trade-off**

I used the plan median to impute `monthly_charges_inr`, which had an MAE of INR 50.25 per subscriber. Using the global mean (MAE INR 194.38) instead would cost an additional INR 144.13 per subscriber in average absolute error; using the global median (MAE INR 187.15) would cost an additional INR 136.90. A global median could be preferable for a plan with very few observed charges, where its plan-specific median may be unstable.

## Part B — Relational Layer and SQL Answers

### How to run Part B

Run these commands from the project root in the activated Python 3.12 virtual environment:

```sh
python3 build_db.py
python3 run_queries.py
cp outputs/sql_q09_features.csv outputs/subscriber_features.csv
python3 part_b_reconcile.py
```

The database is written to `data/care.db`. The scripts write the row counts, constraint checks, query results, feature table, reconciliation results, and engine timings under `outputs/`.

### B-1. Trade-off

For a nightly job on 100 million rows, I would choose DuckDB for q07 and q08 because these analytical queries use window functions. On this small dataset, q07 took 0.0093 seconds in SQLite, 0.0044 seconds in pandas, and 0.0874 seconds in DuckDB; q08 took 0.0362 seconds in SQLite, 0.0399 seconds in pandas, and 0.0126 seconds in DuckDB. These small-table timings are informational and do not establish which engine will be fastest at 100 million rows.

For q05, `UNION ALL` returns **1,501** rows because it keeps subscribers who appear in both sets twice. `UNION` returns **1,261** distinct subscribers. Use `UNION ALL` when duplicates represent separate records that should be retained; use `UNION` when the result should contain each subscriber once.

### B-2. Constraint trade-offs

- `fk_unknown_plan`: The foreign key prevented a subscriber from referencing a plan that does not exist. Without it, plan summaries could omit or misclassify the subscriber.
- `pk_duplicate`: The primary key prevented a second row with subscriber ID `S0001`. Without it, joins and counts could duplicate that subscriber.
- `unique_phone`: The unique constraint prevented two subscriber records from sharing a phone number. Without it, phone-based contact or identity matching could reach the wrong account.
- `not_null_name`: The `NOT NULL` constraint prevented a subscriber from being stored without a name. Without it, reports and support workflows could contain an unidentified subscriber.
- `fk_unknown_subscriber`: The foreign key prevented a ticket from referencing subscriber `S9999`, which does not exist. Without it, ticket metrics could include an orphan ticket that cannot be joined to a subscriber.