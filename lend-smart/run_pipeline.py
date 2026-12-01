"""
Run the Lend Smart pipeline end to end (about 6-8 minutes on a laptop):

    python src/download_data.py      # first time only (Kaggle API token needed)
    python run_pipeline.py           # everything below
    python run_pipeline.py --llm     # also (re)build AI job-title labels (needs ANTHROPIC_API_KEY)

Then try the app:   streamlit run app/streamlit_app.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
sys.path.insert(0, str(Path(__file__).parent / "powerbi"))

import build_pbip  # noqa: E402
import challenger  # noqa: E402
import charts  # noqa: E402
import clean  # noqa: E402
import excel_scorecard  # noqa: E402
import ingest  # noqa: E402
import job_titles  # noqa: E402
import run_queries  # noqa: E402
import scorecard  # noqa: E402
import strategy  # noqa: E402
import stress  # noqa: E402
import powerbi_export  # noqa: E402
import validate  # noqa: E402

LLM = "--llm" in sys.argv

STEPS = [
    ("1  Ingest raw files", ingest.main),
    ("2  Clean, define outcomes", clean.main),
    ("3  SQL analysis (DuckDB)", run_queries.main),
    ("4  Scorecard", scorecard.main),
    ("5  Validation, calibration, stability, leakage demo", validate.main),
    ("6  AI challenger (XGBoost + SHAP)", challenger.main),
    ("7  Recession stress test", stress.main),
    ("8  Strategy: cutoff, policies, loan limits", strategy.main),
    ("9  Excel scorecard calculator", excel_scorecard.main),
    ("10 Job titles -> occupations" + (" (with LLM)" if LLM else ""), lambda: job_titles.main(use_llm=LLM)),
    ("11 Power BI tables", powerbi_export.main),
    ("12 Charts", charts.main),
    ("13 Power BI project (PBIP)", build_pbip.main),
]

if __name__ == "__main__":
    t0 = time.time()
    for name, fn in STEPS:
        print(f"\n=== {name} " + "=" * max(4, 56 - len(name)))
        fn()
    print(f"\nDone in {(time.time() - t0) / 60:.1f} min")
