"""
Stage 1: load the raw Lending Club export into a fast columnar file.

Input   data/raw/accepted_2007_to_2018Q4.csv.gz   (Kaggle: wordsforthewise/lending-club)
Output  data/interim/accepted.parquet             all 2.26M loans, selected columns, raw text values
        docs/leakage_register.md                  every column NOT used for decisions, and why

Columns fall into three groups, and keeping them apart is the core of this stage:

  APPLICATION  known when the bank decides -> may be used by the scorecard
  OUTCOME      what happened afterwards     -> used only to measure results (default, profit, loss)
  LEAKAGE      also known only afterwards   -> never used; a model using them looks perfect and is useless
"""
from __future__ import annotations

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "accepted_2007_to_2018Q4.csv.gz"
RAW_REJ = ROOT / "data" / "raw" / "rejected_2007_to_2018Q4.csv.gz"
OUT = ROOT / "data" / "interim" / "accepted.parquet"
OUT_REJ = ROOT / "data" / "interim" / "rejected.parquet"

APPLICATION = {
    "loan_amnt": "Amount requested",
    "term": "36 or 60 months",
    "emp_title": "Job title, free text (cleaned with an LLM in a later stage)",
    "emp_length": "Years in current job",
    "home_ownership": "Rent / own / mortgage",
    "annual_inc": "Self-reported annual income",
    "verification_status": "Was income verified",
    "purpose": "What the loan is for",
    "addr_state": "US state (reported on, never used as a scoring input)",
    "dti": "Debt-to-income ratio, % (excluding this loan)",
    "delinq_2yrs": "Missed payments (30+ days) in the last 2 years",
    "earliest_cr_line": "Date of the oldest credit account",
    "fico_range_low": "Credit score range, low end (US equivalent of CIBIL)",
    "fico_range_high": "Credit score range, high end",
    "inq_last_6mths": "Credit enquiries in the last 6 months",
    "open_acc": "Open credit accounts",
    "pub_rec": "Public records (e.g. bankruptcies)",
    "revol_bal": "Revolving (card) balance",
    "revol_util": "Revolving utilisation, % of card limits used",
    "total_acc": "Total credit accounts ever",
    "mort_acc": "Mortgage accounts (missing before 2012)",
    "pub_rec_bankruptcies": "Bankruptcies on record",
    "application_type": "Individual or joint",
}
# Lending Club's own decisions at approval time. Known at approval, but they are LC's
# risk opinion, so our scorecard deliberately does NOT use them: they are the
# "current policy" we compare against.
LENDER_DECISION = {
    "grade": "Lending Club risk grade A-G (current policy)",
    "sub_grade": "Sub-grade A1-G5",
    "int_rate": "Interest rate set by Lending Club from the grade",
    "installment": "Monthly payment (follows from amount, rate and term)",
}
OUTCOME = {
    "id": "Loan ID",
    "issue_d": "Month the loan was issued (defines the vintage)",
    "loan_status": "Final or current status: the target",
    "funded_amnt": "Amount actually lent",
    "total_pymnt": "Total received from the borrower: used to measure realised profit",
    "total_rec_prncp": "Principal repaid: used to measure exposure at default",
    "total_rec_int": "Interest received",
    "recoveries": "Money recovered after charge-off: used to measure loss given default",
    "collection_recovery_fee": "Cost of recovering it",
    "last_pymnt_d": "Last payment month: used to date when a default happened",
}
LEAKAGE = {
    "out_prncp": "Principal still outstanding at the data snapshot",
    "total_pymnt_inv": "Payments to investors",
    "total_rec_late_fee": "Late fees paid: only exists if the borrower paid late",
    "last_pymnt_amnt": "Size of the last payment",
    "next_pymnt_d": "Next payment date: blank once a loan is closed",
    "last_credit_pull_d": "Last time LC re-checked credit, often after problems",
    "last_fico_range_high": "Credit score re-pulled AFTER issue: collapses before a default",
    "last_fico_range_low": "Same as above",
    "pymnt_plan": "Borrower placed on a payment plan (a sign of trouble)",
    "hardship_flag": "Borrower in a hardship programme",
    "debt_settlement_flag": "Borrower settled the debt for less",
    "settlement_status": "Status of that settlement",
    "chargeoff_within_12_mths": "Charge-offs in the 12 months before the snapshot (not before issue)",
}


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cols = list(OUTCOME) + list(APPLICATION) + list(LENDER_DECISION) + list(LEAKAGE)
    sel = ", ".join(f'"{c}"' for c in cols)
    con = duckdb.connect()
    con.execute(f"""
        COPY (SELECT {sel} FROM read_csv('{RAW}', all_varchar=true, header=true)
              WHERE id IS NOT NULL AND loan_amnt IS NOT NULL)
        TO '{OUT}' (FORMAT parquet, COMPRESSION zstd)""")
    n = con.execute(f"SELECT count(*) FROM '{OUT}'").fetchone()[0]
    total = con.execute(f"SELECT count(*) FROM read_csv('{RAW}', all_varchar=true, header=true)").fetchone()[0]
    print(f"rows in raw file: {total:,}; kept (have an id and amount): {n:,} -> {OUT.relative_to(ROOT)}")

    # rejected applications: only 9 columns, used to show how selective the lender was
    con.execute(f"""
        COPY (SELECT TRY_CAST("Amount Requested" AS DOUBLE) AS amount_requested,
                     TRY_CAST("Application Date" AS DATE) AS application_date,
                     TRY_CAST("Risk_Score" AS DOUBLE) AS risk_score,
                     TRY_CAST(replace("Debt-To-Income Ratio", '%', '') AS DOUBLE) AS dti,
                     "State" AS addr_state, "Employment Length" AS emp_length
              FROM read_csv('{RAW_REJ}', all_varchar=true, header=true))
        TO '{OUT_REJ}' (FORMAT parquet, COMPRESSION zstd)""")
    nr = con.execute(f"SELECT count(*) FROM '{OUT_REJ}'").fetchone()[0]
    print(f"rejected applications: {nr:,} -> {OUT_REJ.relative_to(ROOT)}")
    write_register(total, n)


def write_register(total: int, kept: int):
    def table(d, use):
        return "\n".join(f"| `{k}` | {v} | {use} |" for k, v in d.items())
    md = f"""# Leakage register

_Auto-generated by `src/ingest.py`._

The raw file has 151 columns and {total:,} rows ({total - kept} footer/blank rows dropped). Only the columns below are kept.
The rule: **a column may be used to make a decision only if the bank would know it on the day it decides.**

## Used by the scorecard (known at application)

| Column | Meaning | Use |
|---|---|---|
{table(APPLICATION, "scorecard input")}

## Lending Club's own decision (the "current policy")

Known at approval, but they are Lending Club's opinion of the risk. Our scorecard is built **without** them,
so it can be compared fairly against them.

| Column | Meaning | Use |
|---|---|---|
{table(LENDER_DECISION, "benchmark only")}

## Outcomes (measure results, never predict with them)

| Column | Meaning | Use |
|---|---|---|
{table(OUTCOME, "target / profit / loss measurement")}

## Leakage: removed from every model

These are only known **after** the loan is issued. A model that uses them looks near-perfect in testing,
because they are partly a record of whether the borrower defaulted, and is useless on the day of the decision.

| Column | Why it leaks | Use |
|---|---|---|
{table(LEAKAGE, "**never**")}

The other ~100 columns in the raw file are not kept: most are detailed credit-bureau counts that exist only from
2012 onwards, joint-application fields, or hardship and settlement details (all post-issue).
`src/leakage_demo.py` shows how much a model that uses the leaky columns over-promises.
"""
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "leakage_register.md").write_text(md)


if __name__ == "__main__":
    main()
