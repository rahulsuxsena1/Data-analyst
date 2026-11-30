"""
Stage 8: lending strategy: who to approve, how much to lend, and what it earns.

Profit of a loan (realised) = total received - amount lent - funding & servicing cost
    COST_RATE = 5% of the amount over the life of a 36-month loan (an explicit, adjustable assumption:
    roughly 3% a year on the average balance plus servicing). Sensitivity at 3% and 7% is reported.

1. Recession-aware cutoff, chosen on 2014 (decision-time data):
     for each score band, net return = (1 - PD) x return on good loans + PD x return on bad loans - cost
     stressed net return = the same with PD x the crisis multiplier from stress.py
   Approve the bands that stay profitable under stress. Then TEST that rule on 2015.
2. Compare policies on 2015 at the same approval rate:
     approve all (what Lending Club did) / our scorecard / Lending Club's grade ranking / AI challenger.
3. Swap sets: who our scorecard approves that the grade policy rejects, and vice versa.
4. Loan limits by score band: the largest loan-to-income ratio whose stressed default rate stays
   below the break-even PD, capped by affordability (total debt payments <= 40% of income).

Output  outputs/unit_economics_2014.csv, outputs/policy_comparison_2015.csv, outputs/profit_curve_2015.csv,
        outputs/swap_sets_2015.csv, outputs/loan_limits.csv, outputs/limit_validation_2015.csv,
        outputs/cost_sensitivity.csv, outputs/model/policy.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
COST_RATE = 0.05
BANDS = [0, 550, 560, 570, 580, 590, 600, 610, 620, 2000]
LTI_EDGES = [0, .10, .15, .20, .25, .30, .40, 10]
MAX_TOTAL_DTI = 40.0          # % of income: existing debts + new instalment
MAX_LOAN = 40000
SUBGRADES = [f"{g}{i}" for g in "ABCDEFG" for i in range(1, 6)]


def load() -> pd.DataFrame:
    cols = ["id", "vintage_year", "score", "pd", "is_bad", "profit", "funded_amnt", "sub_grade", "grade",
            "loan_to_income", "annual_inc", "dti", "int_rate", "loan_amnt", "reason_1", "reason_2", "reason_3"]
    s = pd.read_parquet(ROOT / "data" / "clean" / "scored.parquet", columns=cols)
    b = pd.read_parquet(ROOT / "data" / "clean" / "model_base.parquet", columns=["id"])
    ch = pd.read_parquet(ROOT / "data" / "clean" / "challenger_pd.parquet")
    m = s[s["id"].isin(b["id"])].merge(ch, on="id")
    m["y"] = m["is_bad"].astype(int)
    m["ret"] = m["profit"] / m["funded_amnt"]
    m["band"] = pd.cut(m["score"], BANDS, right=False)
    m["lc_rank"] = m["sub_grade"].map({g: i for i, g in enumerate(SUBGRADES)})
    return m


def unit_economics(d: pd.DataFrame, mult: float, cost: float = COST_RATE) -> pd.DataFrame:
    g = d.groupby("band", observed=True).apply(lambda x: pd.Series({
        "loans": len(x), "pd": x["y"].mean(),
        "good_return": x.loc[x["y"] == 0, "ret"].mean(), "bad_return": x.loc[x["y"] == 1, "ret"].mean(),
        "avg_rate": x["int_rate"].mean()}), include_groups=False)
    g["net_return"] = (1 - g["pd"]) * g["good_return"] + g["pd"] * g["bad_return"] - cost
    sp = (g["pd"] * mult).clip(upper=1)
    g["stressed_pd"] = sp
    g["stressed_net_return"] = (1 - sp) * g["good_return"] + sp * g["bad_return"] - cost
    g["breakeven_pd"] = (g["good_return"] - cost) / (g["good_return"] - g["bad_return"])
    g["approve"] = g["stressed_net_return"] >= 0
    return g.reset_index()


def evaluate(d: pd.DataFrame, approve: pd.Series, name: str, cost: float = COST_RATE) -> dict:
    a = d[approve]
    net = a["profit"].sum() - cost * a["funded_amnt"].sum()
    return {"policy": name, "approval_rate": len(a) / len(d), "loans": len(a), "default_rate": a["y"].mean(),
            "funded_musd": a["funded_amnt"].sum() / 1e6, "net_profit_musd": net / 1e6,
            "net_return_pct": 100 * net / a["funded_amnt"].sum(), "net_profit_per_loan": net / len(a)}


def top_share(d: pd.DataFrame, risk: pd.Series, share: float) -> pd.Series:
    """Approve the `share` of loans with the lowest risk (ties broken randomly but reproducibly)."""
    order = risk.rank(method="first")
    return order <= share * len(d)


def main():
    m = load()
    stress = json.loads((OUT / "stress_multiplier.json").read_text())
    mult = stress["multiplier"]
    d14, d15 = m[m["vintage_year"] == 2014], m[m["vintage_year"] == 2015]

    ue = unit_economics(d14, mult)
    ue.round(4).to_csv(OUT / "unit_economics_2014.csv", index=False)
    approved_bands = ue.loc[ue["approve"], "band"]
    cutoff = int(min(b.left for b in approved_bands))
    print(ue.round(3).to_string(index=False))
    print(f"\nrecession-aware cutoff chosen on 2014: score >= {cutoff}")

    # ---- policies on 2015 at the same approval rate
    ours = d15["score"] >= cutoff
    share = ours.mean()
    rows = [evaluate(d15, pd.Series(True, index=d15.index), "Approve all (what Lending Club did)"),
            evaluate(d15, ours, f"Scorecard, recession-aware cutoff (score >= {cutoff})"),
            evaluate(d15, top_share(d15, d15["lc_rank"] + np.random.default_rng(0).random(len(d15)) * 0.01, share),
                     "Lending Club grade ranking, same approval rate"),
            evaluate(d15, top_share(d15, d15["challenger_pd"], share), "AI challenger (XGBoost), same approval rate")]
    pc = pd.DataFrame(rows)
    base = pc.iloc[0]["net_profit_musd"]
    pc["profit_vs_approve_all_musd"] = pc["net_profit_musd"] - base
    pc.round(4).to_csv(OUT / "policy_comparison_2015.csv", index=False)
    print("\n" + pc.round(3).to_string(index=False))

    # ---- profit curves (2015) for each ranking
    curves = []
    rankers = {"scorecard": -d15["score"] + np.random.default_rng(1).random(len(d15)) * 0.01,
               "lc_grade": d15["lc_rank"] + np.random.default_rng(2).random(len(d15)) * 0.01,
               "challenger": d15["challenger_pd"]}
    for share_ in np.round(np.arange(0.10, 1.0001, 0.02), 2):
        row = {"approval_rate": share_}
        for k, r in rankers.items():
            a = d15[top_share(d15, r, share_)]
            row[f"{k}_net_profit_musd"] = (a["profit"].sum() - COST_RATE * a["funded_amnt"].sum()) / 1e6
            row[f"{k}_default_rate"] = a["y"].mean()
        curves.append(row)
    curve = pd.DataFrame(curves)
    curve.round(4).to_csv(OUT / "profit_curve_2015.csv", index=False)
    best = curve.loc[curve["scorecard_net_profit_musd"].idxmax()]
    print(f"\nhindsight best scorecard approval rate on 2015: {best['approval_rate']:.0%} "
          f"(${best['scorecard_net_profit_musd']:.1f}M)")

    # ---- swap sets vs the grade policy
    lc_ok = top_share(d15, rankers["lc_grade"], share)
    sw = []
    for name, mask in [("Both approve", ours & lc_ok), ("Scorecard only (swap-in)", ours & ~lc_ok),
                       ("Grade only (swap-out)", ~ours & lc_ok), ("Both decline", ~ours & ~lc_ok)]:
        a = d15[mask]
        sw.append({"group": name, "loans": len(a), "default_rate": a["y"].mean(),
                   "net_return_pct": 100 * (a["profit"].sum() - COST_RATE * a["funded_amnt"].sum())
                   / a["funded_amnt"].sum()})
    sw = pd.DataFrame(sw)
    sw.round(4).to_csv(OUT / "swap_sets_2015.csv", index=False)
    print("\n" + sw.round(3).to_string(index=False))

    # ---- cost sensitivity
    sens = []
    for c in [0.03, 0.05, 0.07]:
        u = unit_economics(d14, mult, c)
        ct = int(min(b.left for b in u.loc[u["approve"], "band"])) if u["approve"].any() else None
        a = d15["score"] >= ct
        sens.append({"cost_rate": c, "cutoff": ct, **{k: v for k, v in evaluate(d15, a, "", c).items() if k != "policy"},
                     "approve_all_net_profit_musd": evaluate(d15, pd.Series(True, index=d15.index), "", c)["net_profit_musd"]})
    pd.DataFrame(sens).round(4).to_csv(OUT / "cost_sensitivity.csv", index=False)

    # loss given default and exposure at default, measured on 2014 defaults (decision-time data)
    full = pd.read_parquet(ROOT / "data" / "clean" / "model_base.parquet", columns=["vintage_year", "is_bad", "lgd", "ead", "funded_amnt"])
    bad14 = full[(full["vintage_year"] == 2014) & (full["is_bad"] == 1)]
    lgd = float(bad14["lgd"].mean())
    ead_share = float(bad14["ead"].sum() / bad14["funded_amnt"].sum())
    print(f"2014 defaults: LGD {lgd:.1%}, EAD share {ead_share:.1%}")

    limits = loan_limits(d14, ue, mult, cutoff)
    validate_limits(d15, limits, cutoff)
    portfolio_stress(d15, ue, stress, lgd, ead_share, cutoff)

    policy = {"cutoff_score": cutoff, "cost_rate": COST_RATE, "stress_multiplier": mult,
              "max_total_dti": MAX_TOTAL_DTI, "max_loan": MAX_LOAN, "term_months": 36,
              "lgd": lgd, "ead_share": ead_share,
              "bands": [{"min_score": int(r["band"].left), "max_score": int(r["band"].right),
                         "pd": float(r["pd"]), "stressed_pd": float(r["stressed_pd"]),
                         "avg_rate": float(r["avg_rate"]), "approve": bool(r["approve"])}
                        for _, r in ue.iterrows()],
              "limits": limits.to_dict(orient="records")}
    (OUT / "model" / "policy.json").write_text(json.dumps(policy, indent=1, default=float))


def portfolio_stress(d15: pd.DataFrame, ue: pd.DataFrame, stress: dict, lgd: float, ead: float, cutoff: int):
    """Expected loss and net profit of the 2015 book in normal times and in a 2008-style recession.
    Uses decision-time (2014) band economics, so it is what a risk team would have projected."""
    u = ue.set_index("band")
    rows = []
    for name, book in [("Approve all", d15), (f"Scorecard policy (score >= {cutoff})", d15[d15["score"] >= cutoff])]:
        for scen, mult in [("Normal", 1.0), ("2008-style recession", stress["multiplier"]),
                           ("Severe (upper 95% multiplier)", stress["ci_high"])]:
            b = book.groupby("band", observed=True)["funded_amnt"].sum()
            pdv = (u.loc[b.index, "pd"] * mult).clip(upper=1)
            el = (b * pdv * ead * lgd).sum()
            net = (b * ((1 - pdv) * u.loc[b.index, "good_return"] + pdv * u.loc[b.index, "bad_return"] - COST_RATE)).sum()
            rows.append({"book": name, "scenario": scen, "funded_musd": b.sum() / 1e6,
                         "expected_default_rate": float((b * pdv).sum() / b.sum()),
                         "expected_loss_musd": el / 1e6, "expected_loss_pct": 100 * el / b.sum(),
                         "net_profit_musd": net / 1e6, "net_return_pct": 100 * net / b.sum()})
    r = pd.DataFrame(rows)
    r.round(4).to_csv(OUT / "portfolio_stress_2015.csv", index=False)
    print("\n" + r.round(3).to_string(index=False))


def loan_limits(d14: pd.DataFrame, ue: pd.DataFrame, mult: float, cutoff: int) -> pd.DataFrame:
    """Largest loan-to-income bucket whose stressed default rate stays below that band's break-even PD."""
    d = d14[d14["score"] >= cutoff].copy()
    d["lti_b"] = pd.cut(d["loan_to_income"], LTI_EDGES, right=False)
    rows = []
    for _, u in ue[ue["approve"]].iterrows():
        g = d[d["band"] == u["band"]].groupby("lti_b", observed=True)["y"].agg(["count", "mean"])
        cap = 0.0
        for interval, r in g.iterrows():
            if r["count"] < 200:          # too few loans to judge this size bucket
                break
            if r["mean"] * mult <= u["breakeven_pd"]:
                cap = interval.right if interval.right < 10 else 0.50
            else:
                break
        rows.append({"min_score": int(u["band"].left), "max_score": int(u["band"].right),
                     "breakeven_pd": u["breakeven_pd"], "max_loan_to_income": cap, "avg_rate": u["avg_rate"]})
    out = pd.DataFrame(rows).sort_values("min_score")
    # policy rule: a safer score band never gets a LOWER limit than a riskier one
    # (thin data in the top bands would otherwise produce odd, unexplainable caps)
    out["max_loan_to_income"] = out["max_loan_to_income"].cummax()
    return out


def limit_for(score: float, income: float, dti: float, limits: pd.DataFrame) -> float:
    r = limits[(limits["min_score"] <= score) & (score < limits["max_score"])]
    if r.empty:
        return 0.0
    r = r.iloc[0]
    by_income = r["max_loan_to_income"] * income
    i = r["avg_rate"] / 100 / 12
    room = max(0.0, (MAX_TOTAL_DTI - dti) / 100 * income / 12)          # monthly payment room
    by_afford = room * (1 - (1 + i) ** -36) / i
    return float(np.floor(min(by_income, by_afford, MAX_LOAN) / 500) * 500)


def validate_limits(d15: pd.DataFrame, limits: pd.DataFrame, cutoff: int):
    a = d15[d15["score"] >= cutoff].copy()
    a["limit"] = [limit_for(s, i, x if pd.notna(x) else 20, limits)
                  for s, i, x in zip(a["score"], a["annual_inc"], a["dti"])]
    a["over"] = a["loan_amnt"] > a["limit"]
    v = a.groupby("over").agg(loans=("y", "size"), default_rate=("y", "mean"),
                              funded_musd=("funded_amnt", lambda s: s.sum() / 1e6)).reset_index()
    v["group"] = np.where(v["over"], "Loan above recommended limit", "Within recommended limit")
    v[["group", "loans", "default_rate", "funded_musd"]].round(4).to_csv(OUT / "limit_validation_2015.csv", index=False)
    limits.round(4).to_csv(OUT / "loan_limits.csv", index=False)
    print("\n" + limits.round(3).to_string(index=False))
    print(v.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
