"""
Stage 4: build a bank-style credit scorecard.

Steps
  1. Split by time (how banks validate): learn on loans issued 2010-2013,
     tune on 2014, test on 2015. The model never sees 2007-2009 (the crisis),
     so scoring those loans later is an honest stress test.
  2. Bin each variable into 5-10 bands and compute Weight of Evidence (WOE)
     and Information Value (IV): how strongly each variable separates
     good and bad borrowers.
  3. Keep variables with IV >= 0.02, fit a logistic regression on the WOE values.
  4. Turn the model into points: 600 points = odds of 15 good : 1 bad, and
     every 20 points doubles the odds (PDO = 20). Higher score = safer.
  5. Reason codes: for each applicant, the variables where they lost the most
     points compared with the best band. Those are the top reasons for a decline.

Lending Club's own grade, sub-grade and interest rate are NOT inputs: they are
the "current policy" this scorecard is compared against.

Output  outputs/scorecard_table.csv     every variable, band, WOE and points
        outputs/iv_table.csv            information value per variable
        outputs/model/scorecard.json    everything needed to score a new applicant
        data/clean/scored.parquet       every loan with score, PD and top-3 reasons
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"

TRAIN_YEARS, VALID_YEARS, TEST_YEARS = (2010, 2013), (2014, 2014), (2015, 2015)
BASE_SCORE, BASE_ODDS, PDO = 600, 15, 20
FACTOR = PDO / np.log(2)
OFFSET = BASE_SCORE - FACTOR * np.log(BASE_ODDS)
MIN_IV = 0.02

# numeric variable -> (bin edges, plain-English reason shown to customers)
NUMERIC = {
    "fico":                  ([-np.inf, 670, 680, 690, 700, 710, 720, 735, 750, 775, np.inf], "Credit score"),
    "dti":                   ([-np.inf, 5, 10, 15, 20, 25, 30, np.inf], "Existing debt payments relative to income"),
    "annual_inc":            ([-np.inf, 30e3, 40e3, 50e3, 65e3, 80e3, 100e3, 150e3, np.inf], "Annual income"),
    "loan_to_income":        ([-np.inf, .05, .10, .15, .20, .25, .30, .40, np.inf], "Loan amount relative to income"),
    "inq_last_6mths":        ([-np.inf, 0, 1, 2, 3, np.inf], "Recent credit applications (last 6 months)"),
    "revol_util":            ([-np.inf, 20, 40, 60, 75, 90, np.inf], "Share of card limits already used"),
    "credit_history_months": ([-np.inf, 60, 120, 180, 240, 300, np.inf], "Length of credit history"),
    "emp_years":             ([-np.inf, 0.5, 2, 5, 9, np.inf], "Time in current job"),
    "open_acc":              ([-np.inf, 5, 8, 11, 15, np.inf], "Number of open credit accounts"),
    "total_acc":             ([-np.inf, 10, 17, 25, 35, np.inf], "Total credit accounts"),
    "delinq_2yrs":           ([-np.inf, 0, 1, np.inf], "Missed payments in the last 2 years"),
    "pub_rec":               ([-np.inf, 0, np.inf], "Public records (e.g. bankruptcies)"),
    "loan_amnt":             ([-np.inf, 5e3, 10e3, 15e3, 20e3, 25e3, np.inf], "Loan amount"),
    "mort_acc":              ([-np.inf, 0, 1, 3, np.inf], "Mortgage accounts"),
}
CATEGORICAL = {
    "home_ownership": "Home ownership",
    "purpose": "Purpose of the loan",
    "verification_status": "Income verification",
}
REASONS = {**{k: v[1] for k, v in NUMERIC.items()}, **CATEGORICAL}


def split(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    y = df["vintage_year"]
    return {"train": df[y.between(*TRAIN_YEARS)], "valid": df[y.between(*VALID_YEARS)],
            "test": df[y.between(*TEST_YEARS)]}


def band(df: pd.DataFrame, var: str) -> pd.Series:
    """Assign each row a band label for one variable (missing = its own band)."""
    if var in NUMERIC:
        edges = NUMERIC[var][0]
        b = pd.cut(df[var], edges, right=True)
        labels = b.astype(str).replace("nan", "Missing")
        return labels.str.replace("-inf", "min", regex=False).str.replace("inf", "max", regex=False)
    s = df[var].fillna("Missing").astype(str)
    if var == "home_ownership":
        s = s.where(s.isin(["MORTGAGE", "RENT", "OWN"]), "OTHER")
    return s


def woe_table(train: pd.DataFrame, var: str) -> pd.DataFrame:
    b = band(train, var)
    g = pd.DataFrame({"band": b, "bad": train["is_bad"].astype(int)}).groupby("band")["bad"].agg(["count", "sum"])
    if var == "purpose":                                   # merge rare purposes
        rare = g.index[g["count"] < 1500]
        if len(rare):
            g.loc["other_rare"] = g.loc[rare].sum()
            g = g.drop(rare)
    g = g.rename(columns={"count": "loans", "sum": "bads"})
    g["goods"] = g["loans"] - g["bads"]
    tb, tg = g["bads"].sum(), g["goods"].sum()
    # +0.5 smoothing so tiny bands don't produce infinite WOE
    g["pct_bad"] = (g["bads"] + 0.5) / (tb + 0.5 * len(g))
    g["pct_good"] = (g["goods"] + 0.5) / (tg + 0.5 * len(g))
    g["woe"] = np.log(g["pct_good"] / g["pct_bad"])
    g["iv_part"] = (g["pct_good"] - g["pct_bad"]) * g["woe"]
    g["default_rate"] = g["bads"] / g["loans"]
    g.attrs["rare"] = list(rare) if var == "purpose" else []
    return g.reset_index()


def apply_woe(df: pd.DataFrame, var: str, table: pd.DataFrame, rare: list[str]) -> pd.Series:
    b = band(df, var)
    if rare:
        b = b.where(~b.isin(rare), "other_rare")
    m = dict(zip(table["band"], table["woe"]))
    return b.map(m).fillna(0.0)          # unseen band -> neutral


def fit(df: pd.DataFrame) -> dict:
    parts = split(df)
    train = parts["train"]
    tables, ivs = {}, []
    for var in list(NUMERIC) + list(CATEGORICAL):
        t = woe_table(train, var)
        tables[var] = t
        ivs.append((var, REASONS[var], t["iv_part"].sum()))
    iv = pd.DataFrame(ivs, columns=["variable", "meaning", "iv"]).sort_values("iv", ascending=False)
    iv["strength"] = pd.cut(iv["iv"], [-1, .02, .1, .3, 9], labels=["not useful", "weak", "medium", "strong"])
    keep = iv.loc[iv["iv"] >= MIN_IV, "variable"].tolist()

    X = pd.DataFrame({v: apply_woe(train, v, tables[v], tables[v].attrs["rare"]) for v in keep})
    lr = LogisticRegression(C=1.0, max_iter=1000)
    lr.fit(X, train["is_bad"].astype(int))
    # with WOE inputs, a well-behaved variable gets a NEGATIVE coefficient (higher WOE = safer).
    coefs = dict(zip(keep, lr.coef_[0]))
    wrong = [v for v, c in coefs.items() if c > 0]
    if wrong:                                   # drop variables whose sign flipped (correlated with others)
        keep = [v for v in keep if v not in wrong]
        X = X[keep]
        lr.fit(X, train["is_bad"].astype(int))
        coefs = dict(zip(keep, lr.coef_[0]))
    intercept = lr.intercept_[0]

    # points: score = OFFSET + FACTOR * log(good/bad odds) = OFFSET - FACTOR * (intercept + sum b_i * woe_i)
    n = len(keep)
    rows = []
    for v in keep:
        t = tables[v]
        for _, r in t.iterrows():
            pts = -(coefs[v] * r["woe"] + intercept / n) * FACTOR + OFFSET / n
            rows.append({"variable": v, "meaning": REASONS[v], "band": r["band"], "loans": int(r["loans"]),
                         "default_rate": round(r["default_rate"], 4), "woe": round(r["woe"], 4),
                         "points": round(pts, 1)})
    card = pd.DataFrame(rows)
    model = {"keep": keep, "coefs": coefs, "intercept": intercept, "factor": FACTOR, "offset": OFFSET,
             "rare_purposes": tables["purpose"].attrs["rare"] if "purpose" in keep else [],
             "points": {v: dict(zip(card.loc[card.variable == v, "band"], card.loc[card.variable == v, "points"]))
                        for v in keep},
             "reasons": {v: REASONS[v] for v in keep}, "wrong_sign_dropped": wrong}
    return {"model": model, "card": card, "iv": iv}


def score(df: pd.DataFrame, model: dict) -> pd.DataFrame:
    """Score any loans with the fitted scorecard: total points, PD and top-3 reason codes."""
    pts = {}
    for v in model["keep"]:
        b = band(df, v)
        if v == "purpose" and model["rare_purposes"]:
            b = b.where(~b.isin(model["rare_purposes"]), "other_rare")
        table = model["points"][v]
        neutral = float(np.median(list(table.values())))
        pts[v] = b.map(table).astype(float).fillna(neutral)
    P = pd.DataFrame(pts, index=df.index)
    out = pd.DataFrame(index=df.index)
    out["score"] = P.sum(axis=1).round().astype(int)
    out["pd"] = 1 / (1 + np.exp((out["score"] - model["offset"]) / model["factor"]))
    # reason codes: points lost vs the best band of each variable
    best = pd.Series({v: max(model["points"][v].values()) for v in model["keep"]})
    lost = best - P
    order = np.argsort(-lost.to_numpy(), axis=1)[:, :3]
    names = np.array([model["reasons"][v] for v in model["keep"]])
    for k in range(3):
        out[f"reason_{k + 1}"] = names[order[:, k]]
    return out


def main():
    df = pd.read_parquet(ROOT / "data" / "clean" / "model_base.parquet")
    res = fit(df)
    (OUT / "model").mkdir(parents=True, exist_ok=True)
    res["card"].to_csv(OUT / "scorecard_table.csv", index=False)
    res["iv"].round(4).to_csv(OUT / "iv_table.csv", index=False)
    m = res["model"]
    (OUT / "model" / "scorecard.json").write_text(json.dumps(
        {k: (v if not isinstance(v, dict) or k != "coefs" else {a: float(b) for a, b in v.items()})
         for k, v in m.items() if k != "intercept"} | {"intercept": float(m["intercept"])}, indent=1))
    print(res["iv"].to_string(index=False))
    print(f"variables kept: {len(m['keep'])}; dropped for wrong sign: {m['wrong_sign_dropped']}")

    # score every loan (all years, all terms) for strategy, stress test and dashboards
    loans = pd.read_parquet(ROOT / "data" / "clean" / "loans.parquet")
    s = score(loans, m)
    loans = pd.concat([loans, s], axis=1)
    loans.to_parquet(ROOT / "data" / "clean" / "scored.parquet", index=False)
    mb = loans[loans["id"].isin(df["id"])]
    print(mb.groupby(pd.cut(mb["score"], [0, 560, 580, 600, 620, 640, 660, 999]))["is_bad"]
          .agg(["count", lambda s: s.astype(float).mean()]).round(3))


if __name__ == "__main__":
    main()
