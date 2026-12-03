"""Run end-to-end database initialization, seeding, and sample evaluation verification."""

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.database import SessionLocal, init_db
from src.models import Evaluation, InvariantResult
from src.services.seed import seed_database


def main():
    t0 = time.perf_counter()
    init_db()
    db = SessionLocal()
    try:
        seed_info = seed_database(db, include_sample_conversations=True)
        total_evals = db.query(Evaluation).count()
        total_inv = db.query(InvariantResult).count()
        passed_inv = db.query(InvariantResult).filter(InvariantResult.passed.is_(True)).count()
        elapsed = round(time.perf_counter() - t0, 3)

        summary = {
            "seed_info": seed_info,
            "total_evaluations": total_evals,
            "invariant_checks_passed": f"{passed_inv}/{total_inv}",
            "elapsed_seconds": elapsed,
        }
        print(json.dumps(summary, indent=2))
        assert passed_inv == total_inv, "Invariant failure detected during sample evaluation!"
    finally:
        db.close()


if __name__ == "__main__":
    main()
