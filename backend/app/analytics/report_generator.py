"""Research insights & failure-analysis report generator grounded strictly in logged runs."""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from app.database.db import get_conn, init_db
from app.schemas.evaluation import EvalRunSummary, TaskPredictionRecord
from app.schemas.task import TaskQualityReport


def generate_research_insights(dataset_id: str | None = None, include_mock: bool = False) -> dict[str, Any]:
    """Generate structured research insights strictly from persisted evaluation runs."""
    init_db()
    with get_conn() as conn:
        if dataset_id:
            datasets = conn.execute("SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,)).fetchall()
        else:
            datasets = conn.execute("SELECT * FROM datasets").fetchall()

        run_sql = "SELECT * FROM eval_runs WHERE 1=1"
        params: list[Any] = []
        if dataset_id:
            run_sql += " AND dataset_id = ?"
            params.append(dataset_id)
        if not include_mock:
            run_sql += " AND is_mock = 0"
        runs = conn.execute(run_sql, params).fetchall()

        summaries = [
            s
            for s in (EvalRunSummary.model_validate_json(r["summary_json"]) for r in runs)
            if s.evaluated_tasks > 0
        ]
        run_ids = [s.config.run_id for s in summaries]
        preds: list[TaskPredictionRecord] = []
        if run_ids:
            placeholders = ",".join("?" for _ in run_ids)
            pred_rows = conn.execute(
                f"SELECT prediction_json FROM predictions WHERE run_id IN ({placeholders})",
                run_ids,
            ).fetchall()
            preds = [TaskPredictionRecord.model_validate_json(pr["prediction_json"]) for pr in pred_rows]

        task_rows = conn.execute("SELECT task_id, task_json FROM tasks WHERE is_counterfactual = 1").fetchall()
        cf_map = {}
        for tr in task_rows:
            tdata = json.loads(tr["task_json"])
            cf_map[tr["task_id"]] = tdata.get("counterfactual_variant")

    cf_scores: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for p in preds:
        variant = cf_map.get(p.task_id)
        if variant:
            cf_scores[p.run_id][variant].append(p.score)

    counterfactual_breakdown: dict[str, dict[str, float]] = {}
    for rid, vdict in cf_scores.items():
        counterfactual_breakdown[rid] = {
            v: round(sum(vals) / len(vals), 4) for v, vals in vdict.items() if vals
        }

    findings: list[str] = []
    limitations: list[str] = [
        "Scenes are procedurally rendered 2.5D synthetic industrial environments rather than raw CCTV photographs; domain transfer to real-world camera noise and motion blur requires separate validation.",
        "Visual markers ([A], [B], ...) are used on individual-object tasks to provide unambiguous referents without leaking object IDs.",
    ]

    if not summaries:
        findings.append(
            "No live (non-mock) model evaluation runs have been executed yet. "
            "Configure GEMINI_API_KEY (or another provider) and run an evaluation to populate empirical findings."
        )
    else:
        for s in summaries:
            model_tag = f"{s.config.provider}/{s.config.model_name}"
            ci_txt = (
                f" (95% bootstrap CI: [{s.ci_95_low:.1%}, {s.ci_95_high:.1%}])"
                if s.ci_95_low is not None and s.ci_95_high is not None
                else ""
            )
            findings.append(
                f"{model_tag} achieved {s.overall_accuracy:.1%} overall accuracy across "
                f"{s.evaluated_tasks} verified tasks{ci_txt}."
            )
            if s.category_accuracy:
                best_cat = max(s.category_accuracy.items(), key=lambda kv: kv[1])
                worst_cat = min(s.category_accuracy.items(), key=lambda kv: kv[1])
                findings.append(
                    f"Strongest category for {model_tag}: {best_cat[0]} ({best_cat[1]:.1%}); "
                    f"weakest category: {worst_cat[0]} ({worst_cat[1]:.1%})."
                )
            if "clear (>=0.85)" in s.accuracy_by_occlusion and "occluded (<0.85)" in s.accuracy_by_occlusion:
                c_acc = s.accuracy_by_occlusion["clear (>=0.85)"]
                o_acc = s.accuracy_by_occlusion["occluded (<0.85)"]
                findings.append(
                    f"Occlusion impact on {model_tag}: clear visibility accuracy was {c_acc:.1%} "
                    f"vs {o_acc:.1%} on partially occluded evidence."
                )
            if "easy" in s.difficulty_accuracy and "hard" in s.difficulty_accuracy:
                e_acc = s.difficulty_accuracy["easy"]
                h_acc = s.difficulty_accuracy["hard"]
                findings.append(
                    f"Complexity scaling on {model_tag}: EASY={e_acc:.1%} vs HARD={h_acc:.1%}."
                )

    dataset_stats = [
        TaskQualityReport.model_validate_json(d["quality_report_json"]).model_dump()
        for d in datasets
    ]

    md_lines = [
        "# SITEGUARD AI — Empirical Research Insights Report",
        "",
        "## Experimental Setup",
        f"- Datasets analyzed: {len(datasets)}",
        f"- Evaluation runs analyzed: {len(summaries)} (include_mock={include_mock})",
        "",
        "## Observed Findings",
    ]
    for f_item in findings:
        md_lines.append(f"- {f_item}")
    md_lines.extend(["", "## Limitations"])
    for lim in limitations:
        md_lines.append(f"- {lim}")

    return {
        "dataset_statistics": dataset_stats,
        "evaluated_runs": [s.model_dump() for s in summaries],
        "counterfactual_sensitivity": counterfactual_breakdown,
        "observed_findings": findings,
        "limitations": limitations,
        "markdown_report": "\n".join(md_lines),
    }
