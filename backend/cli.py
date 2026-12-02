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
) -> None:
    """Run blinded multimodal evaluation on validated dataset tasks."""
    rid = run_id or f"eval_{provider}_{uuid.uuid4().hex[:6]}"
    summary = run_evaluation(
        run_id=rid,
        dataset_id=dataset_id,
        provider=provider,
        model_name=model,
        max_tasks=max_tasks,
    )
    typer.echo(summary.model_dump_json(indent=2))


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
