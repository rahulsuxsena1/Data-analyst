# Credit policy memo: personal loans

**To:** Head of Retail Credit · **From:** Credit Risk Analytics · **Re:** Approval cutoff, loan limits and recession resilience

> Based on 2.26 million real Lending Club loans (2007-2018). Lending Club is a US lender; this memo treats it as "the bank"
> to show how a credit risk team would make and defend these decisions. Every number is reproducible with `python run_pipeline.py`.

---

## Recommendation (one page)

**1. Adopt the scorecard with an approval cutoff of 570 points.**
On the 2015 test year (282,787 loans, never used to build or tune anything) it would have approved 74.6% of applicants,
cut the default rate from 14.9% to 11.9%, and raised net profit from **$56.0M to $58.7M** while lending $765M less.

**2. Set loan limits by score band: up to 40% of annual income at 570-580 points, 50% above, and never more than total debt
payments of 40% of income.** 2015 loans above these limits defaulted **16.0%** of the time, vs **11.6%** within them.

**3. Keep the cutoff where it is even though 2014 data says "approve everyone".** The cutoff was chosen to stay profitable
if defaults rise to 2008-crisis levels (×1.47, measured from real crisis loans). That buffer paid off in 2015, when
defaults rose: the lowest score bands lost money after costs.

**4. Run the AI challenger model alongside the scorecard, not instead of it.** At the same approval rate it would have earned
**$62.5M** (+$3.8M over the scorecard). Use its disagreements with the scorecard to find where the scorecard misses risk,
and to decide which new inputs to add at the next model review.

**5. Monitor vintages monthly.** At 12 months on book, the 2016 vintage had charged off 5.65% vs 4.12% for 2014, a warning
visible two years before those loans finished.

| Risk if we don't act | Evidence |
|---|---|
| Approving everyone loses money when funding costs rise | At 7% funding & servicing cost: approve-all **−$16.4M**, scorecard policy **+$5.5M** |
| A 2008-style recession wipes out most of the profit | Approve-all projected profit $148M → **$40M**; scorecard book $125M → **$60M** |
| Large loans to stretched borrowers | Within grade D, default rises from 18% to 27% as the loan grows from <10% to >30% of income |

---

## 1. The current policy

Lending Club approved **7.6%** of 29.9 million applications and priced the approved loans by grade (A-G).

| Grade | Avg rate | Default rate | Realised return before costs |
|---|---:|---:|---:|
| A | 7.2% | 5.5% | 7.3% |
| B | 10.9% | 11.2% | **9.0%** |
| C | 13.9% | 17.9% | 8.7% |
| D | 17.2% | 23.4% | 8.1% |
| E | 19.8% | 28.5% | 6.4% |
| F | 23.3% | 33.0% | 5.3% |
| G | 23.9% | 38.9% | **3.5%** |

Higher interest does not fully pay for higher risk below grade D. Losses are severe when a loan fails: **88.8%** of the amount
still owed is never recovered (unsecured lending), and on average **57%** of the loan is still owed when it defaults.

## 2. The scorecard

Nine inputs, all known on the day of the application: credit score, annual income, mortgage accounts, loan-to-income,
debt-to-income, card utilisation, recent credit enquiries, home ownership and loan purpose. It deliberately excludes Lending
Club's grade, interest rate and instalment, so it can be compared fairly with the current policy.

| Period | Our scorecard (Gini) | Lending Club sub-grade (Gini) |
|---|---:|---:|
| 2010-2013 (training) | 0.31 | 0.28 |
| 2014 (validation) | 0.29 | 0.32 |
| 2015 (test) | 0.30 | 0.36 |
| 2007-2009 crisis (never seen) | 0.30 | 0.28 |

The grade separates good and bad borrowers better on recent loans; it uses far more bureau data. **The scorecard still
earns more**, because the grade turns away high-rate loans that remain profitable. Predicted and actual default rates match
by score band (calibration chart), and the applicant mix stayed stable from 2014 to 2018 (PSI ≤ 0.07).

Every applicant gets **three reason codes**: the factors where they lost the most points. Those are the reasons stated in
a decline letter.

## 3. How the cutoff was chosen

For each score band, using 2014 loans (what the bank knew at decision time):

> net return = (1 − PD) × return on loans repaid + PD × return on loans that default − 5% cost
> stressed net return = the same with PD × 1.47

| Score band | 2014 PD | Net return | Stressed net return | Decision |
|---|---:|---:|---:|---|
| < 550 | 29.2% | +0.6% | −7.6% | Decline |
| 550-560 | 24.5% | +2.2% | −4.2% | Decline |
| 560-570 | 19.4% | +3.6% | −1.3% | Decline |
| 570-580 | 14.8% | +4.5% | +1.0% | **Approve** |
| 580+ | 2.9-11.2% | +2.6 to +4.9% | +2.0 to +2.9% | **Approve** |

In hindsight the most profitable 2015 approval rate was about 88% ($60.5M). The recession-aware cutoff approves 75%: it gives up
some upside in good years in exchange for resilience in bad ones, which is the trade-off a bank's risk appetite is meant to make.

## 4. Policy comparison (2015 test year)

| | Approved | Default rate | Net profit | Net return |
|---|---:|---:|---:|---:|
| Approve all | 100% | 14.9% | $56.0M | 1.55% |
| **Scorecard ≥ 570** | 74.6% | 11.9% | **$58.7M** | 2.06% |
| Grade ranking, same rate | 74.6% | 11.2% | $57.0M | 2.08% |
| AI challenger, same rate | 74.6% | 11.5% | $62.5M | 2.26% |

**Swap sets** vs the grade ranking: 35,165 loans are approved by the scorecard but not the grade (default 22.3%, net return 0.96%),
and 35,165 the other way round (default 18.1%, net return 0.83%). The swapped-in loans default more, but their higher interest
covers it.

## 5. Recession stress test

At the **same score**, 2007-2008 loans defaulted **1.47×** as often as 2010-2012 loans (95% range 1.37-1.57, bootstrap,
2,992 crisis loans). Comparing at the same score separates "the economy got worse" from "the lender approved weaker borrowers".

| 2015 book | Normal | 2008-style (×1.47) | Severe (×1.57) |
|---|---:|---:|---:|
| Approve all: expected loss | 6.3% | 9.3% | 9.9% |
| Approve all: net profit | $148M | $40M | $17M |
| Scorecard ≥ 570: expected loss | 5.1% | 7.5% | 8.0% |
| Scorecard ≥ 570: net profit | $125M | **$60M** | **$45M** |

Projections use 2014 economics, as a risk team would have at the time. Actual 2015 results came in lower for both books
because conditions worsened, which is exactly the gap a recession buffer exists for.

## 6. Loan limits

| Score band | Max loan / annual income | Typical rate |
|---|---:|---:|
| 570-580 | 40% | 13.3% |
| 580 and above | 50% | 7.2-12.0% |

The limit offered is the lower of (band limit × income) and the amount whose instalment keeps total debt payments ≤ 40% of income,
capped at $40,000. Limits never fall as the score improves (a policy rule; thin data in the top bands would otherwise produce odd caps).

## 7. AI: where it is used and where it is not

| Use | Status | Control |
|---|---|---|
| XGBoost challenger + SHAP | Recommended as challenger | Judged on profit; SHAP explains each prediction |
| LLM job-title grouping | Analysis input | Accuracy measured on a held-out hand-labelled sample |
| LLM decision letters | Customer communication | 7 automatic checks (right decision, all reasons, no invented reasons, numbers match, no sensitive topics, notice of rights, length); template fallback |
| Final approve/decline by an opaque model | **Not recommended** | Every decision must be explainable to the customer and the regulator |

## 8. Limitations

US data from one lender; only approved loans have outcomes (reject inference); profit uses Lending Club's pricing and an assumed
5% cost (conclusions hold at 3% and 7%); loan limits come from observed patterns, not experiments; the stress test assumes the
next recession resembles 2008.
