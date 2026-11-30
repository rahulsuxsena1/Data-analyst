"""
Stage 10a: turn 185,000 free-text job titles into 22 occupation groups, with an LLM, measured honestly.

Why: "RN", "registered nurse", "registerd nurse" and "Nurse - ICU" are one occupation. Many entries are
not titles at all but employer names ("boeing co", "kraft foods"). Grouping them lets us ask whether
occupation adds information beyond the scorecard.

Three methods, one yardstick
  * rules  : keyword rules (no API needed, fully transparent)
  * llm    : Claude Opus 5.5 classifies the most common distinct titles (covering ~63% of loans);
             results are cached in outputs/llm/job_title_labels.csv so the pipeline reruns without a key
  * final  : LLM label where available, else the rule label
Both are scored on reference samples labelled by careful review:
  sample A (300 titles) was used to design the groups, rules and prompt;
  sample B (150 titles) was held back and only used for scoring.

Run with an API key to (re)build the LLM labels:   python src/job_titles.py --llm
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
LLM_CACHE = OUT / "llm" / "job_title_labels.csv"
MODEL = "claude-opus-5-5"
MIN_LOANS_FOR_LLM = 5          # titles appearing at least this often (10k titles, ~63% of loans)
BATCH = 250

GROUPS = {
    "MGT": "Management & executive (managers, directors, supervisors, team leads, VPs, CEOs)",
    "OWN": "Business owner / self-employed",
    "SAL": "Sales, retail & marketing (incl. cashiers, account managers, territory managers)",
    "CS": "Customer service",
    "ADM": "Office & administrative support (assistants, clerks, receptionists, billing, processors)",
    "BUS": "Business & operations professionals (analysts, consultants, HR, recruiters, trainers, compliance)",
    "FIN": "Finance, accounting, banking & insurance",
    "IT": "IT & software",
    "ENG": "Engineering & science",
    "HCP": "Healthcare practitioners (nurses, physicians, pharmacists, therapists, technologists)",
    "HCS": "Healthcare support (CNAs, medical assistants, aides, dialysis/lab techs in clinics)",
    "EDU": "Education (teachers, instructors, professors)",
    "LEG": "Legal (attorneys, paralegals)",
    "GOV": "Government & public administration (city, county, state, federal employees)",
    "MIL": "Military, police & security",
    "TRD": "Skilled trades, construction & maintenance (electricians, welders, painters, custodians, laborers)",
    "PRD": "Production & manufacturing (operators, inspectors, quality control)",
    "TRN": "Transportation & logistics (drivers, warehouse, receivers, haulers)",
    "FOOD": "Food service & hospitality (servers, cooks, chefs, bartenders, housekeeping, casino)",
    "SOC": "Personal care & social services (social workers, counselors, care managers, cosmetology, massage)",
    "ART": "Arts, media & communications",
    "UNC": "Unclear: too vague to tell, or an employer name rather than a job",
}
LABELLING_RULES = """Rules:
- Titles with manager/director/supervisor/lead/chief/president go to MGT, EXCEPT individual-contributor roles
  whose function is explicit: account/territory manager -> SAL, care/case manager -> SOC, "pharmacy manager pharmacist" -> HCP,
  release manager -> IT.
- An employer name goes to a group only if every job there belongs to it: "us army" -> MIL, "city of X" -> GOV.
  Otherwise (companies, hospitals, schools, universities) -> UNC.
- Generic one-word titles that could be any field ("tech", "technician", "specialist") -> UNC.
- Fix obvious typos ("registerd nurse" -> HCP)."""

RULES = [  # (group, regex) - first match wins; order encodes priority
    ("OWN", r"\b(owner|own|self employed|self|proprietor|founder)\b"),
    ("GOV", r"\b(city of|county of|state of|us government|federal government|government|usps|postal|tax assessor)\b"),
    ("MIL", r"\b(army|navy|marine|marines|air force|military|usaf|usmc|police|sheriff|deputy|security|sergeant|firefighter|fire fighter|corrections)\b"),
    ("LEG", r"\b(attorney|lawyer|paralegal|legal|counsel)\b"),
    ("HCP", r"\b(nurse|rn|lpn|lvn|physician|doctor|md|pharmacist|therapist|dentist|radiolog\w*|dietitian|medic|slp|technologist|np|pa c|sonographer|paramedic)\b"),
    ("HCS", r"\b(cna|nursing assistant|medical assistant|aide|dialysis|phlebotom\w*|caregiver|home health|pharmacy tech\w*|dental assistant|patient care)\b"),
    ("EDU", r"\b(teacher|professor|instructor|educator|tutor|faculty|lecturer|instructional)\b"),
    ("SAL", r"\b(account manager|territory manager)\b"),
    ("SOC", r"\b(care manager|case manager)\b"),
    ("IT", r"\b(release manager)\b"),
    ("MGT", r"\b(manager|mgr|director|supervisor|president|vp|chief|ceo|cfo|coo|cto|executive director|lead|team leader|head)\b"),
    ("IT", r"\b(software|developer|programmer|it|network|systems analyst|systems engineer|database|dba|qa|data analyst|web|devops|sysadmin|508)\b"),
    ("ENG", r"\b(engineer|eng|scientist|chemist|biolog\w*|statistic\w*|biostatistician|cytogeneticist|draft\w*|lab|geolog\w*)\b"),
    ("FIN", r"\b(accountant|accounting|finance|financial|loan|mortgage|underwriter|claims|auditor|bank|banker|teller|insurance|broker|tax|actuar\w*|controller)\b"),
    ("SAL", r"\b(sales|account executive|cashier|retail|marketing|merchandis\w*|fundrais\w*|representative|realtor)\b"),
    ("CS", r"\b(customer service|csr|call center|client service|member service|product support|customer care)\b"),
    ("BUS", r"\b(analyst|consultant|human resources|hr|recruiter|trainer|buyer|estimator|compliance|planner|auditor)\b"),
    ("ADM", r"\b(admin\w*|assistant|clerk|receptionist|secretary|coordinat\w*|office|billing|processor|front desk|front deck|dispatcher|data entry)\b"),
    ("TRN", r"\b(driver|truck|delivery|warehouse|forklift|logistics|transport\w*|hauler|shipping|receiver|courier|pilot|flight attendant|distribution)\b"),
    ("TRD", r"\b(electrician|welder|mechanic|plumber|carpenter|painter|hvac|heating|maintenance|construction|laborer|laber|custodian|janitor|installer|oiler|superintendent|machinist|lineman)\b"),
    ("PRD", r"\b(production|assembl\w*|inspector|manufactur\w*|quality|operator|packer)\b"),
    ("FOOD", r"\b(server|cook|chef|bartender|waiter|waitress|housekeep\w*|house keper|hotel|restaurant|food|dealer|baker|hostess|barista)\b"),
    ("SOC", r"\b(social worker|counselor|childcare|daycare|caseworker|manicur\w*|cosmetolog\w*|hair|stylist|massage|lmt|dsp|disability|substance abuse|job development|program aide)\b"),
    ("ART", r"\b(editor|writer|designer|artist|photograph\w*|journalist|producer|musician|media|graphic)\b"),
]
_RULES = [(g, re.compile(p)) for g, p in RULES]


def normalize(s: pd.Series) -> pd.Series:
    return (s.fillna("").str.lower().str.replace(r"[^a-z0-9& ]", " ", regex=True)
            .str.replace(r"\s+", " ", regex=True).str.strip())


def rule_label(title: str) -> str:
    if not title:
        return "MISSING"
    for g, pat in _RULES:
        if pat.search(title):
            return g
    return "UNC"


# ---------------------------------------------------------------- LLM
def llm_label_batch(client, titles: list[str]) -> dict[str, str]:
    """Classify one batch of titles. The JSON schema restricts every label to the 22 group codes."""
    groups = "\n".join(f"{k}: {v}" for k, v in GROUPS.items())
    numbered = "\n".join(f"{i}\t{t}" for i, t in enumerate(titles))
    schema = {"type": "object", "additionalProperties": False, "required": ["labels"],
              "properties": {"labels": {"type": "array", "items": {
                  "type": "object", "additionalProperties": False, "required": ["i", "group"],
                  "properties": {"i": {"type": "integer"}, "group": {"type": "string", "enum": list(GROUPS)}}}}}}
    resp = client.beta.messages.create(
        model=MODEL, max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        system=("You classify job titles from US consumer loan applications into occupation groups.\n"
                f"Groups:\n{groups}\n\n{LABELLING_RULES}\nReturn one label for every numbered title."),
        messages=[{"role": "user", "content": f"Titles (index<TAB>title):\n{numbered}"}],
    )
    if resp.stop_reason == "refusal":
        return {}
    text = next(b.text for b in resp.content if b.type == "text")
    out = {}
    for item in json.loads(text)["labels"]:
        if 0 <= item["i"] < len(titles):
            out[titles[item["i"]]] = item["group"]
    return out


def build_llm_cache(titles: list[str]) -> pd.DataFrame:
    import anthropic

    client = anthropic.Anthropic()
    done = pd.read_csv(LLM_CACHE) if LLM_CACHE.exists() else pd.DataFrame(columns=["title", "llm_group"])
    todo = [t for t in titles if t not in set(done["title"])]
    print(f"LLM: {len(todo):,} titles to classify in batches of {BATCH} ({MODEL})")
    LLM_CACHE.parent.mkdir(parents=True, exist_ok=True)
    for k in range(0, len(todo), BATCH):
        batch = todo[k:k + BATCH]
        try:
            res = llm_label_batch(client, batch)
        except anthropic.APIStatusError as e:
            print(f"  batch {k // BATCH}: API error {e.status_code}; leaving these to the rules")
            continue
        new = pd.DataFrame({"title": list(res), "llm_group": list(res.values())})
        done = pd.concat([done, new], ignore_index=True)
        done.to_csv(LLM_CACHE, index=False)                 # save after every batch
        print(f"  batch {k // BATCH + 1}: {len(res)}/{len(batch)} labelled")
    return done


# ---------------------------------------------------------------- evaluation + analysis
def accuracy(ref: pd.DataFrame, labels: dict[str, str] | None, method: str) -> dict:
    pred = ref["title"].map(labels) if labels is not None else ref["title"].map(rule_label)
    covered = pred.notna()
    acc = (pred[covered] == ref.loc[covered, "group"]).mean() if covered.any() else float("nan")
    return {"method": method, "titles": len(ref), "covered": int(covered.sum()), "accuracy_on_covered": acc}


def main(use_llm: bool = False):
    mb = pd.read_parquet(ROOT / "data" / "clean" / "model_base.parquet", columns=["id", "emp_title_raw", "vintage_year", "is_bad"])
    mb["title"] = normalize(mb["emp_title_raw"])
    vc = mb.loc[mb["title"] != "", "title"].value_counts()
    common = vc[vc >= MIN_LOANS_FOR_LLM].index.tolist()

    if use_llm:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            sys.exit("ANTHROPIC_API_KEY is not set: see README (AI steps)")
        build_llm_cache(common)
    llm = (dict(zip(*pd.read_csv(LLM_CACHE)[["title", "llm_group"]].T.values)) if LLM_CACHE.exists() else None)

    # reference evaluation
    rows = []
    for name in ["A_design", "B_holdout"]:
        ref = pd.read_csv(ROOT / "data_reference" / f"job_title_reference_{name}.csv")
        rows.append({"sample": name, **accuracy(ref, None, "keyword rules")})
        if llm is not None:
            rows.append({"sample": name, **accuracy(ref, llm, f"LLM ({MODEL})")})
    ev = pd.DataFrame(rows)
    ev.round(4).to_csv(OUT / "job_title_accuracy.csv", index=False)
    print(ev.round(3).to_string(index=False))

    # label every loan
    uniq = pd.Series(mb["title"].unique())
    rule_map = dict(zip(uniq, uniq.map(rule_label)))
    mb["occupation_rules"] = mb["title"].map(rule_map)
    mb["occupation"] = mb["title"].map(llm).fillna(mb["occupation_rules"]) if llm else mb["occupation_rules"]
    mb["occupation_source"] = "rules" if llm is None else mb["title"].map(llm).notna().map({True: "llm", False: "rules"})
    mb[["id", "occupation", "occupation_rules", "occupation_source"]].to_parquet(
        ROOT / "data" / "clean" / "occupations.parquet", index=False)

    # does occupation add information beyond the scorecard? actual vs scorecard-predicted default
    sc = pd.read_parquet(ROOT / "data" / "clean" / "scored.parquet", columns=["id", "pd"])
    cal = json.loads((OUT / "model" / "calibration.json").read_text())["logodds_shift"]
    import numpy as np
    d = mb.merge(sc, on="id")
    d = d[d["vintage_year"] >= 2014]
    d["pd_cal"] = 1 / (1 + np.exp(-(np.log(d["pd"] / (1 - d["pd"])) + cal)))
    g = d.groupby("occupation").agg(loans=("id", "size"), actual_default=("is_bad", lambda s: s.astype(float).mean()),
                                    predicted_default=("pd_cal", "mean")).reset_index()
    g["actual_minus_predicted_pts"] = 100 * (g["actual_default"] - g["predicted_default"])
    g["group_name"] = g["occupation"].map({**GROUPS, "MISSING": "No job title given"})
    g = g.sort_values("actual_minus_predicted_pts", ascending=False)
    g.round(4).to_csv(OUT / "occupation_vs_scorecard.csv", index=False)
    print("\n" + g[["occupation", "loans", "actual_default", "predicted_default", "actual_minus_predicted_pts"]]
          .round(3).to_string(index=False))
    src = mb["occupation_source"].value_counts(normalize=True).round(3).to_dict()
    print(f"\nlabel source share of loans: {src}")


if __name__ == "__main__":
    main(use_llm="--llm" in sys.argv)
