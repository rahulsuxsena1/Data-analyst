"""
Run the Lend Smart pipeline end to end:   python run_pipeline.py
First time only:                           python src/download_data.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import clean  # noqa: E402
import ingest  # noqa: E402
import run_queries  # noqa: E402

STEPS = [
    ("1 Ingest raw files", ingest.main),
    ("2 Clean and define outcomes", clean.main),
    ("3 SQL analysis", run_queries.main),
]

if __name__ == "__main__":
    t0 = time.time()
    for name, fn in STEPS:
        print(f"\n=== {name} " + "=" * (50 - len(name)))
        fn()
    print(f"\nDone in {time.time() - t0:.0f}s")
