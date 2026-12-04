"""Load finished evaluation runs into a fresh SiteGuard database.

Used by the Hugging Face Space image: the dataset is rebuilt from its seed at
build time, then the saved model runs are inserted so the public demo shows
real results without calling any model API (and without any API key).

Usage: python seed_demo_runs.py <demo_runs_dir>   (run from the backend folder)
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from app.evaluators.baselines import load_accepted_tasks  # noqa: E402
from app.evaluators.runner import _persist_eval_run  # noqa: E402
from app.schemas.evaluation import EvalRunSummary, TaskPredictionRecord  # noqa: E402


def main(runs_dir: Path) -> None:
    for run_dir in sorted(p for p in runs_dir.iterdir() if p.is_dir()):
        summary = EvalRunSummary.model_validate_json((run_dir / "summary.json").read_text(encoding="utf-8"))
        preds = [
            TaskPredictionRecord.model_validate_json(line)
            for line in (run_dir / "predictions.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        known = {t.task_id for t in load_accepted_tasks(summary.config.dataset_id)}
        missing = [p.task_id for p in preds if p.task_id not in known]
        if missing:
            raise SystemExit(
                f"{run_dir.name}: {len(missing)} task ids not in rebuilt dataset "
                f"'{summary.config.dataset_id}' (e.g. {missing[0]}). Dataset build is not reproducing."
            )
        _persist_eval_run(summary, preds)
        print(f"loaded {run_dir.name}: {len(preds)} predictions, accuracy {summary.overall_accuracy:.1%}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
