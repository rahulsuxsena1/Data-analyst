"""Charts for the README, memo and showcase page.  Output: images/*.png"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT, IMG = ROOT / "outputs", ROOT / "images"
SURFACE, INK, INK2, MUTED, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#9a9993", "#e5e4df"
BLUE, ORANGE, RED, GREY, GREEN = "#2a78d6", "#eb6834", "#e34948", "#c9c8c2", "#1baf7a"
plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "text.color": INK,
    "font.size": 10, "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "axes.axisbelow": True, "font.family": "DejaVu Sans"})
NOTE = "Real Lending Club loans. Profit = total repaid - amount lent - 5% funding & servicing cost."


def save(fig, name, note=NOTE):
    if note:
        fig.text(0.01, -0.02, note, fontsize=8, color=MUTED, ha="left")
    IMG.mkdir(exist_ok=True)
    fig.savefig(IMG / name, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"images/{name}")


def profit_curve():
    c = pd.read_csv(OUT / "profit_curve_2015.csv")
    pol = json.loads((OUT / "model" / "policy.json").read_text())
    pc = pd.read_csv(OUT / "policy_comparison_2015.csv")
    fig, ax = plt.subplots(figsize=(9, 4.6))
    for col, color, lab, lw in [("lc_grade_net_profit_musd", GREY, "Lending Club grade ranking", 2),
                                ("scorecard_net_profit_musd", BLUE, "Our scorecard", 2.5),
                                ("challenger_net_profit_musd", ORANGE, "AI challenger (XGBoost)", 2)]:
        ax.plot(c["approval_rate"] * 100, c[col], color=color, lw=lw, label=lab)
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    share = pc.iloc[1]["approval_rate"] * 100
    ax.axvline(share, color=GRID, lw=6, zorder=0)
    ax.annotate(f"Recession-aware cutoff\n(score ≥ {pol['cutoff_score']}, chosen on 2014)\n"
                f"approves {share:.0f}%: ${pc.iloc[1]['net_profit_musd']:.1f}M",
                (share, pc.iloc[1]["net_profit_musd"]), xytext=(-175, -95), textcoords="offset points",
                fontsize=9, color=INK, arrowprops=dict(arrowstyle="-", color=MUTED))
    ax.scatter([100], [pc.iloc[0]["net_profit_musd"]], color=INK2, zorder=5, s=25)
    ax.annotate(f"Approve all: ${pc.iloc[0]['net_profit_musd']:.1f}M", (100, pc.iloc[0]["net_profit_musd"]),
                xytext=(-20, -30), textcoords="offset points", fontsize=9, color=INK2, ha="right",
                arrowprops=dict(arrowstyle="-", color=MUTED))
    ax.set_xlim(10, 103)
    ax.set_xlabel("% of 2015 applicants approved (safest first)")
    ax.set_ylabel("net profit, $ millions")
    ax.set_title("Approving 25% fewer loans earns more: the profit curve on the 2015 test year")
    save(fig, "01_profit_curve.png")


def stress():
    s = pd.read_csv(OUT / "portfolio_stress_2015.csv")
    fig, ax = plt.subplots(figsize=(8.6, 4.2))
    books = s["book"].unique()
    scen = ["Normal", "2008-style recession", "Severe (upper 95% multiplier)"]
    w = 0.26
    for i, sc in enumerate(scen):
        vals = [s[(s.book == b) & (s.scenario == sc)]["net_profit_musd"].iloc[0] for b in books]
        x = np.arange(len(books)) + (i - 1) * w
        ax.bar(x, vals, width=w * 0.92, color=[GREY, ORANGE, RED][i], label=sc)
        for xi, v in zip(x, vals):
            ax.text(xi, v + 2, f"${v:.0f}M", ha="center", fontsize=9, color=INK2)
    ax.set_xticks(np.arange(len(books)), ["Approve all\n(what Lending Club did)", "Our recession-aware\nscorecard policy"])
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("projected net profit, $ millions")
    ax.legend(frameon=False, fontsize=9, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.17))
    ax.set_ylim(0, max(s["net_profit_musd"]) * 1.15)
    m = json.loads((OUT / "stress_multiplier.json").read_text())
    ax.set_title(f"If 2008 happens again: defaults ×{m['multiplier']:.2f}, measured from real crisis loans")
    save(fig, "02_stress_test.png", "Projection for the 2015 book using decision-time (2014) economics. "
         "Multiplier = crisis vs calm default rate at the same score.")


def crisis_by_band():
    b = pd.read_csv(OUT / "stress_by_band.csv")
    fig, ax = plt.subplots(figsize=(8.6, 4))
    x = np.arange(len(b))
    ax.bar(x - 0.2, b["calm_default"] * 100, 0.38, color=GREY, label="Calm years (2010-2012)")
    ax.bar(x + 0.2, b["crisis_default"] * 100, 0.38, color=RED, label="Crisis (2007-2008)")
    ax.errorbar(x + 0.2, b["crisis_default"] * 100,
                yerr=[(b["crisis_default"] - b["crisis_ci_low"]) * 100, (b["crisis_ci_high"] - b["crisis_default"]) * 100],
                fmt="none", ecolor=INK2, capsize=3, lw=1)
    labels = [s.replace("[", "").replace(")", "").replace(", 2000", "+").replace(", ", "-") for s in b["score_band"]]
    labels[0] = "<560"
    ax.set_xticks(x, labels)
    ax.set_xlabel("scorecard score band")
    ax.set_ylabel("default rate, %")
    ax.legend(frameon=False)
    ax.grid(axis="x", visible=False)
    ax.set_title("Same score, worse economy: defaults were ~1.5× higher in the crisis")
    save(fig, "03_crisis_vs_calm.png", "Error bars: 95% interval (only ~3,000 crisis loans). The scorecard never saw these loans.")


def vintages():
    v = pd.read_csv(OUT / "query_results" / "q07_vintage_curves.csv")
    fig, ax = plt.subplots(figsize=(8.6, 4.4))
    years = [2012, 2013, 2014, 2015, 2016, 2017]
    cols = {2012: GREY, 2013: "#a9a8a2", 2014: "#86b6ef", 2015: BLUE, 2016: ORANGE, 2017: RED}
    ends = []
    for y in years:
        d = v[v["vintage_year"] == y]
        ax.plot(d["months_on_book"], d["cum_default_pct"], color=cols[y], lw=2.2 if y >= 2015 else 1.6)
        ends.append([y, d["months_on_book"].iloc[-1], d["cum_default_pct"].iloc[-1]])
    for x0 in sorted({e[1] for e in ends}):                 # nudge labels that share an end point apart
        grp = sorted([e for e in ends if e[1] == x0], key=lambda e: e[2])
        for k in range(1, len(grp)):
            grp[k][2] = max(grp[k][2], grp[k - 1][2] + 0.45)
    for y, x0, y0 in ends:
        ax.text(x0 + 0.5, y0, str(y), color=cols[y], fontsize=9, va="center")
    ax.set_xlabel("months since the loan was issued")
    ax.set_ylabel("cumulative % charged off")
    ax.set_xlim(0, 40)
    ax.set_title("Vintage curves: 2016-2017 loans were going bad faster at the same age")
    save(fig, "04_vintage_curves.png", "36-month loans; each point uses only loans old enough to reach that age by Dec 2018.")


def grades():
    g = pd.read_csv(OUT / "query_results" / "q03_grade_risk_and_return.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    axes[0].bar(g["grade"], g["default_rate_pct"], color=GREY)
    axes[0].set_title("Default rate by Lending Club grade (%)", fontsize=10.5)
    best = g["realised_return_pct"].idxmax()
    axes[1].bar(g["grade"], g["realised_return_pct"], color=[BLUE if i == best else GREY for i in range(len(g))])
    axes[1].set_title("Realised return before costs (%)", fontsize=10.5)
    for ax, col in zip(axes, ["default_rate_pct", "realised_return_pct"]):
        ax.grid(axis="x", visible=False)
        for i, v in enumerate(g[col]):
            ax.text(i, v + 0.4, f"{v:.1f}", ha="center", fontsize=8.5, color=INK2)
    fig.suptitle("Riskier grades charge more interest, but grade G still returned only 3.5%",
                 x=0.01, ha="left", fontweight="bold", fontsize=12, y=1.03)
    save(fig, "05_grade_risk_return.png", "36-month loans issued 2007-2015 with a final outcome (620,779 loans).")


def calibration():
    c = pd.read_csv(OUT / "calibration_test.csv")
    v = pd.read_csv(OUT / "validation_metrics.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4))
    ax = axes[0]
    x = np.arange(len(c))
    ax.bar(x, c["actual_default"] * 100, color=GREY, label="actual")
    ax.plot(x, c["predicted_pd"] * 100, color=BLUE, marker="o", lw=2, label="predicted")
    ax.set_xticks(x, [s.split(",")[0].strip("(") for s in c["band"]], fontsize=8)
    ax.set_xlabel("score band (lower edge)")
    ax.set_title("Calibration, 2015 test year: predicted vs actual %", fontsize=10.5)
    ax.legend(frameon=False)
    ax.grid(axis="x", visible=False)
    ax = axes[1]
    lab = ["train\n2010-13", "valid\n2014", "test\n2015", "crisis\n2007-09"]
    x = np.arange(len(v))
    ax.bar(x - 0.2, v["scorecard_gini"], 0.38, color=BLUE, label="our scorecard (9 inputs)")
    ax.bar(x + 0.2, v["lc_subgrade_gini"], 0.38, color=GREY, label="Lending Club sub-grade")
    ax.set_xticks(x, lab, fontsize=8.5)
    ax.set_ylim(0, 0.45)
    ax.set_title("Gini (higher = better separation)", fontsize=10.5)
    ax.legend(frameon=False, fontsize=8.5)
    ax.grid(axis="x", visible=False)
    fig.suptitle("Validated like a bank: out-of-time, calibrated, benchmarked", x=0.01, ha="left",
                 fontweight="bold", fontsize=12, y=1.03)
    save(fig, "06_validation.png", "Trained on 2010-2013 only. Calibration re-centred once on 2014, never on the test year.")


def occupations():
    o = pd.read_csv(OUT / "occupation_vs_scorecard.csv")
    o = o[o["loans"] >= 2000].sort_values("actual_minus_predicted_pts")
    fig, ax = plt.subplots(figsize=(8.6, 5.4))
    colors = [RED if v > 1.5 else GREEN if v < -1.5 else GREY for v in o["actual_minus_predicted_pts"]]
    names = o["group_name"].str.split(" \\(").str[0].str.replace("No job title given", "No job title given", regex=False)
    ax.barh(names, o["actual_minus_predicted_pts"], color=colors, height=0.65)
    ax.axvline(0, color=INK2, lw=0.8)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("actual default minus scorecard prediction (percentage points)")
    ax.set_title("Occupation carries information the scorecard misses")
    save(fig, "07_occupation_signal.png", "2014-2015 loans. Occupations from 185,000 free-text job titles "
         "(LLM where available, keyword rules otherwise).")


def shap_importance():
    s = pd.read_csv(OUT / "shap_importance.csv").head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.barh(s["meaning"], s["share_pct"], color=ORANGE, height=0.6)
    ax.grid(axis="y", visible=False)
    for i, v in enumerate(s["share_pct"]):
        ax.text(v + 0.3, i, f"{v:.0f}%", va="center", fontsize=8.5, color=INK2)
    ax.set_xlabel("share of the AI model's explanations (mean |SHAP|), %")
    ax.set_title("What drives the AI challenger (SHAP)")
    save(fig, "08_shap_importance.png", "XGBoost on application data only: no Lending Club grade, rate or instalment.")


def funnel():
    f = pd.read_csv(OUT / "query_results" / "q01_approval_funnel.csv")
    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    ax.plot(f["year"], f["approval_rate_pct"], color=BLUE, lw=2.5, marker="o")
    for _, r in f.iterrows():
        ax.text(r["year"], r["approval_rate_pct"] + 0.5, f"{r['approval_rate_pct']:.0f}%", ha="center", fontsize=8.5, color=INK2)
    ax.set_ylim(0, 18)
    ax.set_ylabel("% of applications approved")
    ax.set_title(f"Lending Club approved only {f['approved'].sum() / f['applications'].sum():.1%} of "
                 f"{f['applications'].sum() / 1e6:.1f}M applications, and got stricter")
    save(fig, "09_approval_funnel.png", "Approved loans vs rejected applications by year (Lending Club public data).")


def main():
    for f in (profit_curve, stress, crisis_by_band, vintages, grades, calibration, occupations, shap_importance, funnel):
        f()


if __name__ == "__main__":
    main()
