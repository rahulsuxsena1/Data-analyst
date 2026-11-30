# Data dictionary

**Source:** Lending Club loan data 2007-2018Q4 (Kaggle dataset `wordsforthewise/lending-club`), downloaded by `src/download_data.py`.

| File | Rows | What |
|---|---:|---|
| `accepted_2007_to_2018Q4.csv.gz` | 2,260,701 | Every approved loan, 151 columns |
| `rejected_2007_to_2018Q4.csv.gz` | 27,648,741 | Every rejected application, 9 columns |

The column-by-column classification (application data, Lending Club's decision, outcome, leakage) is in
[`leakage_register.md`](leakage_register.md). Columns added during cleaning:

| Column | Meaning |
|---|---|
| `term_months`, `issue_date`, `vintage_year`, `vintage_q` | Parsed term and issue date; vintage = issue year / quarter |
| `status_group`, `is_bad` | good (Fully Paid) / bad (Charged Off, Default) / open (still running; `is_bad` empty) |
| `matured` | The loan had reached its end date by the December 2018 snapshot |
| `fico` | Midpoint of the credit score range |
| `credit_history_months` | Months between the oldest credit account and the issue date |
| `emp_years` | Years in current job ("10+ years" → 10, "< 1 year" → 0.5) |
| `loan_to_income` | Loan amount ÷ annual income |
| `profit` | Total received − amount lent (finished loans only) |
| `ead` | Principal still owed when a loan defaulted |
| `lgd` | Share of that amount not recovered after recoveries and collection fees |
| `months_to_default` | Months from issue to the last payment of a defaulted loan (used for vintage curves) |
| `score`, `pd`, `reason_1..3` | Scorecard points, probability of default and top-3 reason codes (`src/scorecard.py`) |
| `challenger_pd` | XGBoost probability of default (`src/challenger.py`) |
| `occupation` | One of 22 groups from the free-text job title (`src/job_titles.py`) |
