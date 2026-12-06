"""Research insights & failure-analysis report generator grounded strictly in logged runs."""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from app.database.db import get_conn, init_db
from app.evaluators.human_eval import load_human_scores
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
        # Human baseline runs are a reference point, not a model under test.
        run_sql += " AND provider != 'human'"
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
            if s.config.blind:
                model_tag += " [BLIND: no image]"
            if s.config.perturbation:
                model_tag += f" [{s.config.perturbation}]"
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

    # ---- Model vs non-visual baselines -------------------------------------------------
    baseline_rows: list[dict[str, Any]] = []
    image_runs = {}
    for s in summaries:
        model_tag = f"{s.config.provider}/{s.config.model_name}"
        if not s.config.blind and not s.config.perturbation:
            image_runs.setdefault((s.config.dataset_id, model_tag), s)
        if s.baselines:
            baseline_rows.append({
                "run_id": s.config.run_id,
                "model": model_tag,
                "input": "blind (no image)" if s.config.blind else (f"image ({s.config.perturbation})" if s.config.perturbation else "image"),
                "n_tasks": s.evaluated_tasks,
                "accuracy": s.overall_accuracy,
                "random": s.baselines["random"]["overall"],
                "majority": s.baselines["majority"]["overall"],
                "lift_over_majority": s.lift_over_majority,
            })
            if not s.config.blind and not s.config.perturbation:
                findings.append(
                    f"{model_tag} scored {s.overall_accuracy:.1%} vs {s.baselines['majority']['overall']:.1%} for "
                    f"always guessing the most common answer and {s.baselines['random']['overall']:.1%} for random "
                    f"guessing on the same {s.evaluated_tasks} tasks (lift over majority: "
                    f"{(s.lift_over_majority or 0) * 100:+.1f} pts)."
                )

    blind_gaps: list[dict[str, Any]] = []
    for s in summaries:
        if not s.config.blind:
            continue
        model_tag = f"{s.config.provider}/{s.config.model_name}"
        img = image_runs.get((s.config.dataset_id, model_tag))
        if img is None:
            findings.append(f"{model_tag} answered {s.overall_accuracy:.1%} correctly WITHOUT seeing the image.")
            continue
        gap = round(img.overall_accuracy - s.overall_accuracy, 4)
        blind_gaps.append({
            "model": model_tag,
            "image_run": img.config.run_id,
            "blind_run": s.config.run_id,
            "image_accuracy": img.overall_accuracy,
            "blind_accuracy": s.overall_accuracy,
            "vision_gap": gap,
        })
        findings.append(
            f"Vision dependence for {model_tag}: {img.overall_accuracy:.1%} with the image vs "
            f"{s.overall_accuracy:.1%} blind ({gap * 100:+.1f} pts attributable to seeing the image)."
        )

    # ---- Camera-realism robustness: same model, clean vs degraded images ---------------
    robustness: list[dict[str, Any]] = []
    for s in summaries:
        if not s.config.perturbation:
            continue
        model_tag = f"{s.config.provider}/{s.config.model_name}"
        clean = image_runs.get((s.config.dataset_id, model_tag))
        if clean is None:
            continue
        robustness.append({
            "model": model_tag,
            "perturbation": s.config.perturbation,
            "clean_accuracy": clean.overall_accuracy,
            "perturbed_accuracy": s.overall_accuracy,
            "drop": round(clean.overall_accuracy - s.overall_accuracy, 4),
            "perturbed_run": s.config.run_id,
        })
        findings.append(
            f"Robustness of {model_tag} to {s.config.perturbation}: {clean.overall_accuracy:.1%} clean vs "
            f"{s.overall_accuracy:.1%} degraded ({-(clean.overall_accuracy - s.overall_accuracy) * 100:+.1f} pts)."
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
    human = load_human_scores(dataset_id) if dataset_id else None
    if human and human.get("majority_vote_accuracy") is not None:
        kappas = [p["cohen_kappa"] for p in human["pairwise_agreement"] if p["cohen_kappa"] is not None]
        k_txt = f", mean Cohen's kappa {sum(kappas) / len(kappas):.2f}" if kappas else ""
        findings.append(
            f"Human validation: {human['n_annotators']} annotators answered {human['n_tasks']} sampled tasks blind; "
            f"majority-vote accuracy against the reference answers was {human['majority_vote_accuracy']:.1%}{k_txt}. "
            f"{len(human['suspect_reference_answers'])} tasks had humans agreeing against the reference."
        )
        md_lines.append(f"- {findings[-1]}")
    if baseline_rows:
        md_lines.extend([
            "",
            "## Model vs Non-Visual Baselines",
            "Random = expected accuracy of a uniform guess. Majority = always answering the most common "
            "answer for that question family. Both are scored on the same tasks as the model.",
            "",
            "| Run | Model | Input | Tasks | Accuracy | Random | Majority | Lift vs majority |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ])
        for r in baseline_rows:
            md_lines.append(
                f"| `{r['run_id']}` | {r['model']} | {r['input']} | {r['n_tasks']} | {r['accuracy']:.1%} | "
                f"{r['random']:.1%} | {r['majority']:.1%} | {(r['lift_over_majority'] or 0) * 100:+.1f} pts |"
            )
    if robustness:
        md_lines.extend([
            "",
            "## Camera-Realism Robustness",
            "Same tasks, same model; only image quality changes. Reference answers are unchanged.",
            "",
            "| Model | Degradation | Clean | Degraded | Change |",
            "| --- | --- | ---: | ---: | ---: |",
        ])
        for r in robustness:
            md_lines.append(
                f"| {r['model']} | {r['perturbation']} | {r['clean_accuracy']:.1%} | "
                f"{r['perturbed_accuracy']:.1%} | {-r['drop'] * 100:+.1f} pts |"
            )
    curve_runs = [s for s in summaries if s.difficulty_curves and not s.config.blind and not s.config.perturbation]
    if curve_runs:
        md_lines.extend(["", "## Difficulty Curves (clean-image runs)", "Accuracy (n) in each bin of a controlled scene variable."])
        titles = {
            "evidence_visibility": "Visibility of the least-visible evidence object",
            "objects_in_scene": "Objects in the scene",
            "ppe_lookalikes": "PPE questions with vs without look-alike items (cloth cap, hi-vis-coloured shirt)",
        }
        for var, title in titles.items():
            bins = [b["bin"] for b in curve_runs[0].difficulty_curves.get(var, [])]
            if not bins:
                continue
            md_lines.extend(["", f"**{title}**", "", "| Model | " + " | ".join(bins) + " |", "| --- |" + " ---: |" * len(bins)])
            for s in curve_runs:
                cells = []
                for b in s.difficulty_curves.get(var, []):
                    cells.append(f"{b['accuracy']:.0%} ({b['n']})" if b["accuracy"] is not None else f"– ({b['n']})")
                md_lines.append(f"| {s.config.provider}/{s.config.model_name} | " + " | ".join(cells) + " |")
    md_lines.extend(["", "## Limitations"])
    for lim in limitations:
        md_lines.append(f"- {lim}")

    return {
        "dataset_statistics": dataset_stats,
        "evaluated_runs": [s.model_dump() for s in summaries],
        "counterfactual_sensitivity": counterfactual_breakdown,
        "model_vs_baselines": baseline_rows,
        "vision_gap": blind_gaps,
        "human_validation": human,
        "robustness": robustness,
        "observed_findings": findings,
        "limitations": limitations,
        "markdown_report": "\n".join(md_lines),
    }
