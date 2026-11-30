"""
Stage 2: clean the loans, define default, and decide which loans can be used for what.

Input   data/interim/accepted.parquet
Output  data/clean/loans.parquet        every loan, cleaned (portfolio views, vintages, SQL)
        data/clean/model_base.parquet   loans with a FINAL outcome, used to build and test the scorecard
        docs/cleaning_log.md            every step, with row counts and the reason for it
        outputs/cleaning_steps.csv

Key decisions (each is logged):
  * DEFAULT ("bad")  = Charged Off or Default. Good = Fully Paid. Anything else is still running.
  * The scorecard is built only on 36-month loans issued 2007-2015: by the data snapshot (Dec 2018)
    every one of them has reached its end date, so its outcome is final. Using later loans would
    count only the ones that ended early, which are mostly early defaults or early repayments.
  * Joint applications are excluded from the scorecard (their income and DTI are combined values).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = pd.Timestamp("2018-12-01")          # latest issue month in the file = data snapshot
MODEL_FROM, MODEL_TO = pd.Timestamp("2007-01-01"), pd.Timestamp("2015-12-01")

BAD = {"Charged Off", "Default", "Does not meet the credit policy. Status:Charged Off"}
GOOD = {"Fully Paid", "Does not meet the credit policy. Status:Fully Paid"}

NUMERIC = ["loan_amnt", "funded_amnt", "annual_inc", "dti", "delinq_2yrs", "fico_range_low", "fico_range_high",
           "inq_last_6mths", "open_acc", "pub_rec", "revol_bal", "revol_util", "total_acc", "mort_acc",
           "pub_rec_bankruptcies", "int_rate", "installment", "total_pymnt", "total_rec_prncp", "total_rec_int",
           "recoveries", "collection_recovery_fee", "last_fico_range_low", "last_fico_range_high",
           "total_rec_late_fee", "out_prncp", "last_pymnt_amnt"]


class Log:
    def __init__(self):
        self.rows = []

    def step(self, name, before, after, note):
        self.rows.append((name, before, after, note))
        print(f"{name:<52} {before:>10,} -> {after:>10,}  {note}")


def month(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, format="%b-%Y", errors="coerce")


def months_between(a: pd.Series, b: pd.Series) -> pd.Series:
    return (b.dt.year - a.dt.year) * 12 + (b.dt.month - a.dt.month)


def emp_years(s: pd.Series) -> pd.Series:
    s = s.fillna("").str.strip()
    out = s.str.extract(r"(\d+)")[0].astype(float)
    out[s.str.startswith("<")] = 0.5
    out[s.isin(["", "n/a"])] = np.nan
    return out


def main():
    log = Log()
    df = pd.read_parquet(ROOT / "data" / "interim" / "accepted.parquet")
    n0 = len(df)
    log.step("Load (all accepted loans)", n0, n0, "2007-2018 Lending Club export")

    for c in NUMERIC:
        df[c] = pd.to_numeric(df[c].str.replace("%", "", regex=False).str.strip(), errors="coerce")
    df["term_months"] = df["term"].str.extract(r"(\d+)")[0].astype(float)
    df["issue_date"] = month(df["issue_d"])
    df["earliest_cr_date"] = month(df["earliest_cr_line"])
    df["last_pymnt_date"] = month(df["last_pymnt_d"])
    df["emp_years"] = emp_years(df["emp_length"])
    log.step("Parse text formats", n0, n0,
             '"36 months" -> 36, "13.5%" -> 13.5, "10+ years" -> 10, "Dec-2015" -> date')

    b = len(df)
    df = df[df["issue_date"].notna() & df["loan_amnt"].gt(0) & df["loan_status"].notna()]
    log.step("Drop rows without issue date, amount or status", b, len(df), "unusable rows")

    # outcome
    df["status_group"] = np.select([df["loan_status"].isin(BAD), df["loan_status"].isin(GOOD)],
                                   ["bad", "good"], "open")
    df["is_bad"] = (df["status_group"] == "bad").astype("Int8")
    df.loc[df["status_group"] == "open", "is_bad"] = pd.NA
    df["policy_exception"] = df["loan_status"].str.startswith("Does not meet").astype(int)
    df["vintage_year"] = df["issue_date"].dt.year
    df["vintage_q"] = df["issue_date"].dt.to_period("Q").astype(str)
    df["maturity_date"] = df["issue_date"] + pd.to_timedelta(df["term_months"] * 30.44, unit="D")
    df["matured"] = (df["maturity_date"] <= SNAPSHOT + pd.Timedelta(days=31)).astype(int)
    log.step("Define outcome", len(df), len(df),
             "bad = Charged Off/Default; good = Fully Paid; open = still running (Current, Late, Grace)")

    # derived application features
    df["fico"] = (df["fico_range_low"] + df["fico_range_high"]) / 2
    df["credit_history_months"] = months_between(df["earliest_cr_date"], df["issue_date"])
    df["loan_to_income"] = df["loan_amnt"] / df["annual_inc"].where(df["annual_inc"] > 0)
    df["installment_to_income"] = df["installment"] / (df["annual_inc"].where(df["annual_inc"] > 0) / 12)
    df["emp_title_raw"] = df["emp_title"].fillna("").str.strip()

    # bad values
    b_inc = int((df["annual_inc"].isna() | (df["annual_inc"] <= 0)).sum())
    b_dti = int(((df["dti"] < 0) | (df["dti"] > 100)).sum())
    df.loc[(df["dti"] < 0) | (df["dti"] > 100), "dti"] = np.nan
    df.loc[df["revol_util"] > 150, "revol_util"] = np.nan
    df.loc[df["credit_history_months"] < 0, "credit_history_months"] = np.nan
    log.step("Null impossible values", len(df), len(df),
             f"{b_dti:,} DTI outside 0-100 and revolving utilisation > 150% set to missing; "
             f"{b_inc:,} loans with no positive income flagged")

    # realised economics (outcome side: measurement only)
    fin = df["status_group"] != "open"
    df["profit"] = np.where(fin, df["total_pymnt"] - df["funded_amnt"], np.nan)
    df["ead"] = np.where(df["status_group"] == "bad", (df["funded_amnt"] - df["total_rec_prncp"]).clip(lower=0), np.nan)
    net_rec = (df["recoveries"] - df["collection_recovery_fee"]).clip(lower=0)
    df["lgd"] = np.where(df["ead"] > 0, ((df["ead"] - net_rec) / df["ead"]).clip(0, 1), np.nan)
    df["months_to_default"] = np.where(
        df["status_group"] == "bad",
        months_between(df["issue_date"], df["last_pymnt_date"]).fillna(0).clip(lower=0) + 1, np.nan)
    log.step("Add realised profit, EAD, LGD, months to default", len(df), len(df),
             "profit = total received - amount lent; EAD = principal still owed at default; "
             "LGD = share of EAD not recovered")

    out = ROOT / "data" / "clean"
    out.mkdir(parents=True, exist_ok=True)
    keep = [c for c in df.columns if c not in ("term", "issue_d", "earliest_cr_line", "last_pymnt_d", "emp_length",
                                                "emp_title", "maturity_date")]
    df[keep].to_parquet(out / "loans.parquet", index=False)

    # modelling base
    m = df
    b = len(m)
    m = m[m["term_months"] == 36]
    log.step("Model base: 36-month loans only", b, len(m), "60-month loans issued after 2013 have not finished")
    b = len(m)
    m = m[(m["issue_date"] >= MODEL_FROM) & (m["issue_date"] <= MODEL_TO)]
    log.step("Model base: issued 2007-2015", b, len(m), "all reached their end date by the Dec 2018 snapshot")
    b = len(m)
    m = m[m["status_group"] != "open"]
    log.step("Model base: final outcome only", b, len(m), "a few matured loans were still Late or in Grace")
    b = len(m)
    m = m[m["application_type"].fillna("Individual") == "Individual"]
    log.step("Model base: individual applications", b, len(m), "joint income/DTI are combined values")
    b = len(m)
    m = m[m["annual_inc"] > 0]
    log.step("Model base: positive income", b, len(m), "income is needed for affordability and limits")
    m[keep].to_parquet(out / "model_base.parquet", index=False)
    print(f"model base default rate: {m['is_bad'].astype(float).mean():.3%}")

    (ROOT / "outputs").mkdir(exist_ok=True)
    pd.DataFrame(log.rows, columns=["step", "rows_before", "rows_after", "note"]).to_csv(
        ROOT / "outputs" / "cleaning_steps.csv", index=False)
    write_log(log, df, m)


def write_log(log: Log, df: pd.DataFrame, m: pd.DataFrame):
    yr = df.groupby("vintage_year").agg(loans=("id", "size"), finished=("status_group", lambda s: (s != "open").mean()),
                                        bad_rate_finished=("is_bad", lambda s: s.astype(float).mean()))
    lines = ["# Cleaning log", "", "_Auto-generated by `src/clean.py`._", "",
             "| # | Step | Rows before | Rows after | Change | Decision / note |", "|---|---|---:|---:|---:|---|"]
    for i, (n, b, a, note) in enumerate(log.rows, 1):
        lines.append(f"| {i} | {n} | {b:,} | {a:,} | {a - b:+,} | {note} |")
    lines += ["", "## Why the scorecard uses only 2007-2015 36-month loans", "",
              "Loans still running have no outcome yet. Looking only at the **finished** loans from recent years is",
              "misleading: a loan that finished early either defaulted early or was repaid early.", "",
              "| Issue year | Loans | Share finished | Default rate among finished |", "|---|---:|---:|---:|"]
    for y, r in yr.iterrows():
        lines.append(f"| {y} | {r['loans']:,.0f} | {r['finished']:.0%} | {r['bad_rate_finished']:.1%} |")
    lines += ["", f"**Model base:** {len(m):,} loans, default rate {m['is_bad'].astype(float).mean():.2%}.",
              "Recent vintages are still used where the comparison is fair: vintage curves compare every vintage at",
              "the **same age** (months since issue), and stability checks use only application data."]
    (ROOT / "docs" / "cleaning_log.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
