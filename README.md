The supplied brief covers **Part A: Ingest, Validate and Clean**. It ends at README questions A-1 and A-2. Parts B–E are not included.

### **A-1. Audit findings**

The three most consequential findings are the 1,136 raw contract values that violate the allowed labels, the 90 missing tenure values, and the 60 missing monthly charges. Unnormalized contract labels would split the same contract type into multiple categories, distorting its relationship with churn. Missing tenure and monthly charges would weaken the model’s ability to learn how subscriber tenure and price relate to churn.

### **A-2. Imputation trade-off**

I used the plan median to impute `monthly_charges_inr`, which had an MAE of INR 50.25 per subscriber. Using the global mean (MAE INR 194.38) instead would cost an additional INR 144.13 per subscriber in average absolute error; using the global median (MAE INR 187.15) would cost an additional INR 136.90. A global median could be preferable for a plan with very few observed charges, where its plan-specific median may be unstable.