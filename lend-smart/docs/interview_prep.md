# Interview prep: Lend Smart, Survive the Storm

Read this out loud until you can answer without looking. If an answer feels shaky, open the file it points to.
**Do not put the project on your CV until you can.**

---

## The 60-second pitch

> "I built a credit policy for a bank using 2.26 million real Lending Club loans. It decides who to approve, how much to lend,
> and how much the bank would lose if a 2008-style recession hit. Instead of stopping at model accuracy, I chose the approval
> cutoff for profit: approving 25% fewer loans earned $2.7 million more on a year the model never saw. I measured the recession
> effect from the real 2008 loans in the data: at the same score, defaults were 1.47 times higher, and I picked a cutoff that
> stays profitable even then, and put it all in a Power BI report with a live cutoff slicer. I also used AI where it helps, and measured it: an XGBoost challenger explained with SHAP,
> an LLM to clean 185,000 job titles, and AI-written decision letters with guardrails that are emailed automatically."

---

## Data

**Q: Why did you only model 36-month loans from 2007-2015?**
Because they're the only ones with a final outcome. The data stops in December 2018, so a loan issued in 2017 is still running.
If you look only at the finished ones from recent years, you see the loans that ended early, which are mostly early defaults or
early repayments, so the default rate is wrong. The cleaning log shows it year by year (`docs/cleaning_log.md`).

**Q: What is data leakage, and did you find any?**
Using information the bank wouldn't have on the day it decides. Lending Club's file has columns like "total payments received" and
a credit score re-pulled after the loan. Adding three of them lifts the Gini from 0.28 to 0.93: a model that looks brilliant and is
useless. I also caught a subtle one: the challenger's top input was instalment ÷ income, but the instalment comes from the interest
rate, which Lending Club sets from its own grade. I removed it (`docs/leakage_register.md`).

**Q: How do you define default?**
"Charged Off" or "Default". "Fully Paid" is good. Anything still running (Current, Late, Grace period) has no outcome yet.

**Q: What did the rejected applications tell you?**
Lending Club approved only 7.6% of 29.9 million applications, falling to 5% by 2018. It also means every model learns only from
approved borrowers. Banks call that reject inference; I discuss it as a limitation rather than pretend to solve it.

---

## SQL (DuckDB)

**Q: Why DuckDB?**
It runs SQL directly on Parquet files on a laptop. Queries over 2.26M loans and 27.6M rejections take under a second, with no server.

**Q: Explain a window function you used.**
In `q08` I compare each quarter's 12-month default rate with the same quarter a year earlier: `LAG(d12, 4) OVER (ORDER BY vintage_q)`.
In `q11`, `sum(funded) OVER (ORDER BY funded DESC)` gives a running share, showing how concentrated lending is in the top states.

**Q: What is a vintage curve?**
All loans issued in the same period, tracked by months since issue. Comparing vintages at the same age is fair even when some are young.
At 12 months the 2016 vintage had charged off 5.65% vs 4.12% for 2014, an early warning long before those loans finished.

---

## The scorecard

**Q: What is Weight of Evidence?**
For each band of a variable, ln(share of good borrowers in the band ÷ share of bad borrowers). Positive = safer than average.
It puts every variable on the same scale, handles missing values as their own band, and makes the model easy to turn into points.

**Q: And Information Value?**
How strongly a variable separates good from bad overall. Below 0.02 is useless. Credit score was strongest (0.15); I kept 9 variables above 0.02.

**Q: How do points work?**
600 points = odds of 15 good to 1 bad, and every 20 points doubles the odds. So 620 means 30:1. Each variable contributes points from
its band. It's how banks present scorecards, because a credit officer can see exactly where the score came from.

**Q: How do reason codes work?**
For each variable I compare the applicant's points with the best band's points. The three biggest gaps are the reasons. They're
what a decline letter has to state.

**Q: Your scorecard is less accurate than Lending Club's own grade on 2015. Isn't that bad?**
On 2015, yes: Gini 0.30 vs 0.36. Their grade uses far more bureau data. On 2010-13 and on the crisis loans mine was better. But the
point of the project is the next answer: my policy still earns more money.

---

## Validation

**Q: What is Gini?**
2 × AUC − 1. AUC is the chance that a random defaulter scores lower than a random good borrower. Gini 0 = coin toss, 1 = perfect.
Retail credit scorecards typically land around 0.3-0.6.

**Q: Why test on later years instead of a random split?**
The model will be used on future applicants. Learning on 2010-13 and testing on 2015 checks it still works when conditions change.

**Q: What is calibration?**
Whether a predicted 10% default rate really means 10%. I re-centred the predictions once on 2014 and then checked them on 2015 by score band; they match closely.

**Q: What is PSI?**
Population Stability Index: whether today's applicants score like the training applicants. It stayed below 0.1 from 2014 to 2018,
yet defaults rose, so the change came from the economy and borrower behaviour, not from who applied. That difference
(population drift vs performance drift) is a good thing to point out.

---

## Strategy

**Q: How did you choose the cutoff?**
On 2014 data, for each score band: net return = (1 − PD) × return on repaid loans + PD × return on defaulted loans − 5% cost.
Then the same with PD × 1.47, the crisis multiplier. I approved the bands that stay profitable under stress: score 570 and above.
Then I tested that rule on 2015.

**Q: Why not just pick the cutoff with the best profit on past data?**
On 2014 every band was profitable, so that would say "approve everyone". In 2015 defaults rose and the lowest bands lost money.
The stress buffer is what protected the policy.

**Q: Why is "most accurate" not "most profitable"?**
Mistakes cost different amounts. Lending Club's grade avoids more defaults but also turns away high-interest loans that still pay off.
At the same approval rate it earned $57.0M; my scorecard earned $58.7M.

**Q: What's a swap set?**
The applicants one policy approves and the other declines. Mine swaps in 35,165 loans that default more (22.3% vs 18.1%) but earn more
(0.96% vs 0.83% net return), because their interest rates are higher.

**Q: How did you decide loan limits?**
Within each score band, the largest loan-to-income ratio whose stressed default rate stays below break-even, capped by affordability
(total debt payments ≤ 40% of income). Loans above the limit defaulted 16.0% vs 11.6% within it.

**Q: What are PD, LGD and EAD?**
Probability of default, loss given default (share never recovered: 88.8% here, because the loans are unsecured), and exposure at
default (how much is still owed: 57% of the loan on average). Expected loss = PD × LGD × EAD.

---

## Stress test

**Q: How did you measure the recession effect?**
I scored the 2007-2008 loans with a model that never saw them, and compared their default rates with 2010-2012 loans **of the same score**.
Ratio: 1.47, bootstrap 95% range 1.37-1.57. Same-score comparison separates "the economy got worse" from "the lender approved weaker people".

**Q: What did it show?**
If 2008 repeated, the approve-everyone book's projected profit falls from $148M to $40M; the scorecard book from $125M to $60M.
The smaller book earns more in a recession.

**Q: Limitations?**
Only ~3,000 crisis loans, so I report a range. And the next recession may not look like 2008.

---

## Power BI

**Q: How does the cutoff slicer work?**
`Cutoff` is a calculated table, `GENERATESERIES(520, 650, 5)`. The slicer lists its values, and the measure
`Cutoff Value = SELECTEDVALUE(Cutoff[Value], 570)` reads the choice (570 if nothing is selected). Every strategy measure
filters the score table with it. It's the same mechanism as Power BI's What-if parameter, written out by hand.

**Q: Why the `VAR c = [Cutoff Value]` line?**
`CALCULATE` doesn't accept a measure inside a column filter like `score >= [Cutoff Value]`. Storing it in a variable first
evaluates it once, outside the filter, which is both legal and faster.

**Q: Why does your default-rate card filter to 36-month loans issued up to 2015?**
Without it the card shows about 20% instead of 13.9%: recent loans only count if they ended early, which means mostly early
defaults. It's the unfinished-loans trap, and the measure is where you stop it reaching a manager's dashboard.

**Q: Why no relationships in the model?**
Each table is a pre-aggregated summary for one view; none needs to filter another. With the raw loan table I'd build a star
schema, like in my first project.

**Q: Why build the report as a PBIP instead of a .pbix?**
A Power BI Project is plain text, so every measure and visual is reviewable in git and can be regenerated from the pipeline.

---

## AI

**Q: Why XGBoost only as a challenger?**
It earns more ($62.5M vs $58.7M at the same approval rate), but banks must explain and govern every decision. The scorecard is transparent;
the challenger shows where the scorecard misses risk and what to add at the next model review.

**Q: What is SHAP?**
A way to split one prediction into each input's contribution. For one applicant: "small-business purpose raised risk the most, then 4 recent
credit applications; a good credit score lowered it."

**Q: How did you use an LLM for job titles, and how do you know it worked?**
185,000 free-text titles ("RN", "registerd nurse", "boeing co") into 22 occupation groups. The model can only answer with one of the 22 codes
(a JSON schema enum). I scored it on 150 hand-labelled titles that I never looked at while writing the prompt. Keyword rules got 92% on the
titles I wrote them from but only 73% on the held-out ones: that gap is overfitting, and it's the bar the LLM has to beat.

**Q: How do you stop the AI letter from inventing reasons?**
It only receives the facts of the decision. Then seven checks run on every letter: right decision, every reason mentioned, no other reason
mentioned, every number matches, no sensitive topics like age or gender, the required notice of rights word for word, and length. If any
check fails, a fixed template is sent instead, and the app shows which one was used.

**Q: How is the email safe?**
Dry run is on by default (emails are saved to a folder, not sent). Only allow-listed addresses can receive mail. There's an hourly limit,
every attempt is logged, and the Gmail app password lives only in a private `.env` file that is never committed.

---

## "What would you do next?"

1. Add more bureau variables available from 2012 onwards and re-run the challenger comparison.
2. Price risk, not just select it: set interest rates by score band instead of using Lending Club's.
3. Reject inference: estimate how rejected applicants would have performed.
4. Rebuild on Indian data (CIBIL scores, RBI stress-test rules) if a dataset is available.
