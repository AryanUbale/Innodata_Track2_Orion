"""Command-line interface for dataset generation, blinded model evaluation, and reporting."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path
from typing import Optional
import typer

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.analytics.report_generator import generate_research_insights
from app.core.config import get_settings
from app.evaluators.baselines import dataset_baselines
from app.evaluators.human_eval import export_human_sheet, score_human_answers
from app.evaluators.runner import run_evaluation
from app.services.dataset_factory import build_dataset

cli = typer.Typer(help="SITEGUARD AI — Visual Benchmark Factory CLI")


@cli.command("build-dataset")
def cmd_build_dataset(
    dataset_id: str = typer.Option("siteguard_v1", help="Unique dataset ID"),
    name: str = typer.Option("SiteGuard Industrial Benchmark v1", help="Human-readable name"),
    scenes_per_difficulty: int = typer.Option(8, help="Scenes generated per difficulty level"),
    counterfactual_groups: int = typer.Option(4, help="Counterfactual triplet groups"),
    base_seed: int = typer.Option(2026, help="Deterministic random seed"),
    balance: bool = typer.Option(True, "--balance/--no-balance", help="Downsample skewed answers so guessing can't score well"),
) -> None:
    """Generate, validate, and persist a benchmark dataset."""
    ds_dir, quality = build_dataset(
        dataset_id=dataset_id,
        name=name,
        scenes_per_difficulty=scenes_per_difficulty,
        counterfactual_groups=counterfactual_groups,
        base_seed=base_seed,
        balance_answers=balance,
    )
    typer.echo(f"Dataset built at: {ds_dir}")
    typer.echo(quality.model_dump_json(indent=2))


@cli.command("evaluate")
def cmd_evaluate(
    dataset_id: str = typer.Option("siteguard_v1", help="Dataset ID to evaluate"),
    provider: str = typer.Option("gemini", help="Provider: gemini | openai | anthropic | mock_demo"),
    model: Optional[str] = typer.Option(None, help="Model name override"),
    max_tasks: Optional[int] = typer.Option(None, help="Cap number of tasks evaluated"),
    run_id: Optional[str] = typer.Option(None, help="Custom evaluation run ID"),
    blind: bool = typer.Option(False, "--blind", help="Blind baseline: send the question WITHOUT the image"),
) -> None:
    """Run blinded multimodal evaluation on validated dataset tasks."""
    rid = run_id or f"eval_{provider}{'_blind' if blind else ''}_{uuid.uuid4().hex[:6]}"
    summary = run_evaluation(
        run_id=rid,
        dataset_id=dataset_id,
        provider=provider,
        model_name=model,
        max_tasks=max_tasks,
        blind=blind,
    )
    typer.echo(summary.model_dump_json(indent=2))


@cli.command("baselines")
def cmd_baselines(
    dataset_id: str = typer.Option("siteguard_v1", help="Dataset ID"),
    as_json: bool = typer.Option(False, "--json", help="Print raw JSON"),
) -> None:
    """Show random-guess and majority-answer baselines (no model calls)."""
    import json

    b = dataset_baselines(dataset_id)
    if as_json:
        typer.echo(json.dumps(b, indent=2))
        return
    typer.echo(f"Baselines for {dataset_id} ({b['n_tasks']} accepted tasks)\n")
    typer.echo(f"{'category':32} {'random':>8} {'majority':>9}")
    for cat in b["random"]["by_category"]:
        typer.echo(f"{cat:32} {b['random']['by_category'][cat]:8.1%} {b['majority']['by_category'][cat]:9.1%}")
    typer.echo(f"{'OVERALL':32} {b['random']['overall']:8.1%} {b['majority']['overall']:9.1%}\n")
    typer.echo("Most skewed question families (majority answer share):")
    worst = sorted(b["majority"]["by_question_family"].items(), key=lambda kv: -kv[1]["majority_share"])
    for fam, info in worst[:8]:
        typer.echo(f"  {info['majority_share']:4.0%} '{info['majority_answer']}'  n={info['n']:<4} {fam[:70]}")


@cli.command("human-export")
def cmd_human_export(
    dataset_id: str = typer.Option("siteguard_v1", help="Dataset ID"),
    n: int = typer.Option(100, help="Number of tasks in the stratified sample"),
    seed: int = typer.Option(7, help="Sampling seed"),
    out_dir: Optional[Path] = typer.Option(None, help="Output folder (default: experiments/human_eval_<dataset>)"),
) -> None:
    """Write a blind HTML answer sheet for human annotators (no reference answers)."""
    out = export_human_sheet(dataset_id, n=n, seed=seed, out_dir=out_dir)
    typer.echo(f"Wrote {n}-task answer sheet to {out}")
    typer.echo("Each annotator opens index.html, answers alone, and clicks 'Download my answers'.")
    typer.echo(f"Then run: python cli.py human-score --dataset-id {dataset_id} answers_*.csv")


@cli.command("human-score")
def cmd_human_score(
    answer_files: list[Path] = typer.Argument(..., help="One answers_<name>.csv per annotator"),
    dataset_id: str = typer.Option("siteguard_v1", help="Dataset ID"),
) -> None:
    """Score human answers vs reference answers and measure inter-annotator agreement."""
    r = score_human_answers(dataset_id, answer_files)
    typer.echo(f"Human validation for {dataset_id}: {r['n_annotators']} annotators, {r['n_tasks']} tasks\n")
    for name, s in r["per_annotator"].items():
        acc = f"{s['accuracy']:.1%}" if s["accuracy"] is not None else "n/a"
        typer.echo(f"  {name:20} answered {s['answered']:4}  accuracy vs reference {acc}")
    for p in r["pairwise_agreement"]:
        k = p["cohen_kappa"]
        typer.echo(f"  agreement {p['annotators'][0]} vs {p['annotators'][1]}: {p['agreement']:.1%} (kappa {k if k is not None else 'n/a'})")
    if r["majority_vote_accuracy"] is not None:
        typer.echo(f"\nMajority-vote human accuracy: {r['majority_vote_accuracy']:.1%}")
    for cat, acc in r["majority_vote_by_category"].items():
        typer.echo(f"  {cat:32} {acc:.1%}")
    if r["suspect_reference_answers"]:
        typer.echo(f"\n{len(r['suspect_reference_answers'])} tasks where humans agree with each other but NOT the reference (inspect these):")
        for s in r["suspect_reference_answers"][:15]:
            typer.echo(f"  {s['task_id']}: reference={s['reference_answer']!r} humans={s['human_majority']!r}")


@cli.command("report")
def cmd_report(
    dataset_id: Optional[str] = typer.Option(None, help="Filter report to a dataset ID"),
    include_mock: bool = typer.Option(False, help="Include mock demo runs"),
    out_file: Optional[Path] = typer.Option(None, help="Write markdown report to file"),
) -> None:
    """Generate empirical research report from logged experiments."""
    insights = generate_research_insights(dataset_id=dataset_id, include_mock=include_mock)
    md = insights["markdown_report"]
    if out_file:
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(md, encoding="utf-8")
        typer.echo(f"Wrote report to {out_file}")
    else:
        typer.echo(md)


if __name__ == "__main__":
    cli()
