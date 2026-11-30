# Reference labels

Small, hand-reviewed files that the pipeline needs and that cannot be regenerated from the raw data.

| File | What it is |
|---|---|
| `job_title_reference_A_design.csv` | 300 job titles drawn at random from loans (loan-weighted), labelled into the 22 occupation groups defined in `src/job_titles.py`. Used while **designing** the groups, the keyword rules and the LLM prompt. |
| `job_title_reference_B_holdout.csv` | 150 further titles, never looked at while writing the rules or the prompt. Used **only for scoring** both methods, so the reported accuracy is not flattered. |

**How the labels were made:** by careful review during development, following the written labelling rules in
`src/job_titles.py` (`LABELLING_RULES`). Some titles are genuinely ambiguous ("rn clinical supervisor", "school counselor");
the rules decide those consistently. If you use this project, re-check a few dozen labels yourself: it is the best way to
see how messy the field is, and to be able to defend the accuracy numbers in an interview.
