# Lend Smart, Survive the Storm

**Who to lend to, how much, and what a recession would cost.** A bank-style credit risk project on **2.26 million real loans**
(Lending Club, 2007-2018), including the loans issued during the 2008 crisis.

SQL (DuckDB) · Python · scorecard modelling · XGBoost + SHAP · stress testing · Excel · Power BI · Claude API · Gmail automation

> **The pitch:** "I built a credit policy for a bank: who to lend to, how much, how profitable that is, and how much it would
> lose in a recession, from 2.26 million real loans. I used AI where it adds value and measured it: an AI challenger model
> explained with SHAP, an LLM to clean 185,000 messy job titles, and AI-written decision letters that are checked by
> guardrails and emailed automatically."

[Credit policy memo](docs/credit_policy_memo.md) · [Excel scorecard](outputs/Lend_Smart_Scorecard.xlsx) · [SQL](sql/queries.sql) ·
[Decision app](app/streamlit_app.py) · [Power BI dashboard](docs/POWERBI_GUIDE.md) · [Interview prep](docs/interview_prep.md)

---

## Results in one table

All figures are on the **2015 test year**: 282,787 loans that were never used to build or tune anything.

| Policy | Approved | Default rate | Net profit |
|---|---:|---:|---:|
| Approve all (what Lending Club did) | 100% | 14.9% | $56.0M |
| **Our scorecard, recession-aware cutoff (score ≥ 570)** | 74.6% | 11.9% | **$58.7M** |
| Lending Club's own grade ranking, same approval rate | 74.6% | **11.2%** | $57.0M |
| **AI challenger (XGBoost), same approval rate** | 74.6% | 11.5% | **$62.5M** |

Net profit = total repaid − amount lent − 5% funding & servicing cost (an explicit assumption, tested at 3% and 7%).

![Profit curve](images/01_profit_curve.png)

**Three things that make this different from a typical "loan default prediction" project:**

1. **Approving 25% fewer loans made more money.** Success is measured in profit, not accuracy. Lending Club's grade picks
   loans with *fewer* defaults but earns *less*, because it turns away higher-interest loans that still pay off.
2. **A stress test from the real 2008 crisis.** At the same score, crisis-era borrowers defaulted **1.47× as often**
   (95% range 1.37-1.57). If 2008 repeated, the approve-everyone book would fall from $148M to **$40M**; the scorecard
   book would fall from $125M to **$60M**, and so earn *more* in a recession despite being 21% smaller.
3. **The cutoff was chosen to survive that recession.** Using 2014 data, I approved only the score bands that stay
   profitable even if defaults rise by 1.47×. A cutoff chosen on 2014 profits alone would have said "approve everyone",
   and lost money in 2015 when defaults rose.

![Stress test](images/02_stress_test.png)

## What was built

| Stage | What | Where |
|---|---|---|
| **Data** | 2.26M approved loans + 27.6M rejected applications from Kaggle; every column classified as *decision-time*, *outcome*, *lender's own grade* or *leaks the future* | [`src/ingest.py`](src/ingest.py), [`docs/leakage_register.md`](docs/leakage_register.md) |
| **Cleaning** | Formats, outcome definition, realised profit, EAD and LGD per loan; the **unfinished-loans trap** handled by modelling only 36-month loans issued 2007-2015 (620,779 loans, all finished) | [`src/clean.py`](src/clean.py), [`docs/cleaning_log.md`](docs/cleaning_log.md) |
| **SQL** | 14 DuckDB queries: approval funnel, vintage curves, grade risk vs return, crisis vs calm, loss components, concentration (CTEs, `LAG`, `RANK`, `ROW_NUMBER`, window running totals) | [`sql/queries.sql`](sql/queries.sql), [`docs/sql_results.md`](docs/sql_results.md) |
| **Scorecard** | Weight-of-Evidence binning, Information Value, logistic regression → points (600 = 15:1 odds, 20 points doubles the odds), **top-3 reason codes** for every applicant. Lending Club's grade, rate and instalment are **not** inputs | [`src/scorecard.py`](src/scorecard.py), [`outputs/scorecard_table.csv`](outputs/scorecard_table.csv) |
| **Validation** | Out-of-time (learn 2010-13, tune 2014, test 2015), Gini/KS vs Lending Club's sub-grade, calibration, stability index (PSI), and a **leakage demo** | [`src/validate.py`](src/validate.py) |
| **AI challenger** | XGBoost on the same application data, SHAP explanations, compared **in profit** at the same approval rate | [`src/challenger.py`](src/challenger.py) |
| **Stress test** | Crisis (2007-08) vs calm (2010-12) default rates **at the same score**, bootstrap range, portfolio projection | [`src/stress.py`](src/stress.py) |
| **Strategy** | Recession-aware cutoff, policy comparison, swap sets, **loan limits** by score band (loan-to-income cap + affordability), cost sensitivity | [`src/strategy.py`](src/strategy.py) |
| **Excel** | Working scorecard calculator: type an applicant, get score, PD, decision, reasons and loan limit, all live formulas; cross-checked against Python on real applicants | [`outputs/Lend_Smart_Scorecard.xlsx`](outputs/Lend_Smart_Scorecard.xlsx) |
| **LLM data cleaning** | 185,000 job titles → 22 occupation groups with Claude, scored on a **held-out** hand-labelled sample against keyword rules | [`src/job_titles.py`](src/job_titles.py) |
| **Decision app + email** | Apply → score → AI-written letter checked by **7 guardrails** → Gmail (allowlist, dry-run by default, rate limit, log) | [`app/`](app/), [`src/letters.py`](src/letters.py), [`src/emailer.py`](src/emailer.py) |
| **Power BI** | 3-page report generated as a Power BI Project: 12 tables, 25 DAX measures, and a **live cutoff slicer** (calculated parameter table) that recomputes approvals, defaults and profit. Validated with Microsoft's TMDL reader and report schemas | [`powerbi/`](powerbi/), [`powerbi_data/`](powerbi_data/), [`docs/POWERBI_GUIDE.md`](docs/POWERBI_GUIDE.md) |

## More findings

| | |
|---|---|
| ![Crisis vs calm](images/03_crisis_vs_calm.png) | ![Vintage curves](images/04_vintage_curves.png) |
| ![Grades](images/05_grade_risk_return.png) | ![Validation](images/06_validation.png) |
| ![Occupation](images/07_occupation_signal.png) | ![SHAP](images/08_shap_importance.png) |

- **Lending Club approved only 7.6%** of 29.9 million applications, and got stricter: 15% in 2013, 5% in 2018.
- **Higher interest didn't cover the risk at the bottom:** grade B returned 9.0% before costs, grade G only 3.5% despite charging 23.9%.
- **Loan size matters within every grade:** grade-D loans default 18% when the loan is under 10% of income and 27% when it is over 30%.
  2015 loans above our recommended limit defaulted **16.0%** vs **11.6%** within it.
- **Vintage curves gave an early warning:** at 12 months, the 2016 vintage had charged off 5.65% vs 4.12% for 2014,
  while the applicant mix (PSI ≤ 0.02) barely changed. The economy and borrower behaviour changed, not who applied.
- **Occupation adds signal the scorecard misses:** drivers default 4.6 points more than predicted, applicants with no job title 5.1 more, IT workers 1.9 less.

## Honest results worth knowing

- **Our 9-input scorecard is less accurate than Lending Club's own grade on 2015** (Gini 0.30 vs 0.36); it was better on
  2010-13 and on the crisis loans. Lending Club's grade uses far more bureau data. The AI challenger narrows the gap (0.33).
  Yet the scorecard policy still **earns more** than ranking by grade, because accuracy is not profit.
- **The leakage trap is real:** adding three columns known only after the loan (e.g. the credit score re-pulled later)
  lifts the Gini from 0.28 to **0.93**. That model would look brilliant and be useless on the day of the decision.
- **I caught one subtle leak myself:** the AI challenger's top input was instalment ÷ income, but the instalment is computed from the
  interest rate, which Lending Club sets from its grade. Removing it dropped the challenger's Gini from 0.35 to 0.33: honest, and fair.
- **Keyword rules for job titles score 92% on the sample they were written from, but 73% on a held-out sample.** That gap is
  overfitting, and it's the bar the LLM must beat.

## Run it

```bash
pip install -r requirements.txt
python src/download_data.py          # ~650 MB from Kaggle (needs a Kaggle API token)
python run_pipeline.py               # ~6 minutes: every table, model, chart, Excel file
pytest -q                            # 19 tests: cleaning, guardrails, email safety, engine, LLM paths (mocked)
streamlit run app/streamlit_app.py   # the decision app
```

**AI and email (optional, on your own computer):** copy `.env.example` to `.env` and fill it in.

| Setting | What it does |
|---|---|
| `ANTHROPIC_API_KEY` | Enables Claude-written letters and `python run_pipeline.py --llm` for job titles. Without it, letters use a fixed template and job titles use keyword rules; the project still runs end to end. |
| `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` | Gmail sending. Turn on 2-Step Verification, then create an **app password** (Google account → Security → App passwords). |
| `EMAIL_ALLOWLIST` | Only these addresses (or `@domains`) can receive email. |
| `DRY_RUN` | `true` (default) saves emails to `outbox/` instead of sending. |

`.env` is in `.gitignore` and must never be committed.

## Limitations

- **US data from one lender (2007-2018).** Indian lending uses CIBIL scores and RBI rules; the method transfers, the numbers don't.
- **We only see approved loans.** Outcomes for the 27.6M rejected applicants are unknown (*reject inference*), so every model
  learns from a pre-filtered group.
- **Profit uses Lending Club's own pricing** and an assumed 5% funding & servicing cost; the conclusions hold at 3% and 7%.
- **Loan limits come from observed patterns, not experiments.** Nobody was lent a different amount to see what would happen.
- **The stress test assumes the next recession looks like 2008**, and rests on ~3,000 crisis loans (hence the confidence range).
- **LLM outputs can be wrong:** accuracy is measured on a held-out sample, and letters must pass guardrails or fall back to a template.

**How this maps to Indian lending:** FICO ↔ CIBIL score; "charged off" ↔ NPA write-off; stress testing ↔ RBI's stress-testing
guidelines; reason codes ↔ the requirement to tell a borrower why they were declined. A bank or NBFC would rebuild the same
pipeline on its own bureau and repayment data.
