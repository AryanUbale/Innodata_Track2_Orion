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
) -> None:
    """Generate, validate, and persist a benchmark dataset."""
    ds_dir, quality = build_dataset(
        dataset_id=dataset_id,
        name=name,
        scenes_per_difficulty=scenes_per_difficulty,
        counterfactual_groups=counterfactual_groups,
        base_seed=base_seed,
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
    typer.echo("Most skewed question templates (majority answer share):")
    worst = sorted(b["majority"]["by_template"].items(), key=lambda kv: -kv[1]["majority_share"])
    for tpl, info in worst[:8]:
        typer.echo(f"  {tpl:30} n={info['n']:<4} '{info['majority_answer']}' = {info['majority_share']:.0%}")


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
