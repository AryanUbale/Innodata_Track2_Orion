"""Non-visual reference baselines: how far can you get on this benchmark without looking?

Two baselines are computed directly from the task set (no model calls):

* ``random`` — the expected accuracy of a uniform guess over the answer space.
  Yes/No → 1/2, multiple choice → 1/len(choices), integer → 1/size of the
  integer range observed for that question family.
* ``majority`` — always answer the most common reference answer for the
  question family (same question text once ``[A]``-style markers are removed,
  i.e. only what the model can see), estimated **leave-one-out** (the task being scored is
  excluded from the counts) so the baseline never peeks at its own answer.

The third baseline, ``blind``, is a real model run where the model receives the
question but no image (``run_evaluation(..., blind=True)``). Comparing a model's
image accuracy against these three numbers shows how much of its score actually
comes from visual understanding rather than answer priors or language cues.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Iterable

from app.database.db import get_conn, init_db
from app.schemas.task import AnswerType, BenchmarkTask, ValidationStatus
from app.services.answer_balance import question_family

_TRAILING_INDEX = re.compile(r"_\d+$")


def template_key(task: BenchmarkTask) -> str:
    """Question template a task was generated from, e.g. ``attr_helmet_worker``.

    Task IDs look like ``<scene_id>__<template>[_<target index>]``.
    """
    suffix = task.task_id.split("__", 1)[1] if "__" in task.task_id else task.category.value
    return _TRAILING_INDEX.sub("", suffix)


def _answer_key(value: Any) -> str:
    return str(value).strip().lower()


def random_expected_accuracy(task: BenchmarkTask, integer_support: dict[str, int]) -> float:
    """Expected accuracy of a uniform random guess for one task."""
    if task.answer_type == AnswerType.BOOLEAN:
        return 0.5
    if task.choices:
        return 1.0 / len(task.choices)
    if task.answer_type == AnswerType.INTEGER:
        return 1.0 / max(1, integer_support.get(question_family(task), 1))
    return 0.0


def _integer_support(pool: Iterable[BenchmarkTask]) -> dict[str, int]:
    """Size of the integer answer range (min..max) seen for each integer question family."""
    values: dict[str, list[int]] = defaultdict(list)
    for t in pool:
        if t.answer_type == AnswerType.INTEGER:
            try:
                values[question_family(t)].append(int(t.reference_answer))
            except (TypeError, ValueError):
                continue
    return {k: (max(v) - min(v) + 1) for k, v in values.items() if v}


def _majority_guess(counts: Counter, own_answer: str) -> str | None:
    """Most common answer after removing the task's own answer (leave-one-out)."""
    loo = counts.copy()
    loo[own_answer] -= 1
    loo = +loo  # drop zero/negative entries
    if not loo:
        return None
    best = max(loo.values())
    return sorted(a for a, c in loo.items() if c == best)[0]  # deterministic tie-break


def compute_baselines(
    pool: list[BenchmarkTask],
    scored_task_ids: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Compute random and leave-one-out majority baselines.

    ``pool`` is the full set of accepted tasks used to estimate answer priors.
    ``scored_task_ids`` restricts scoring to a subset (e.g. the tasks a model
    run actually evaluated) so the comparison is like-for-like.
    """
    integer_support = _integer_support(pool)
    tpl_counts: dict[str, Counter] = defaultdict(Counter)
    cat_counts: dict[str, Counter] = defaultdict(Counter)
    for t in pool:
        tpl_counts[question_family(t)][_answer_key(t.reference_answer)] += 1
        cat_counts[t.category.value][_answer_key(t.reference_answer)] += 1

    wanted = set(scored_task_ids) if scored_task_ids is not None else None
    scored = [t for t in pool if wanted is None or t.task_id in wanted]

    rand_by_cat: dict[str, list[float]] = defaultdict(list)
    maj_by_cat: dict[str, list[float]] = defaultdict(list)
    for t in scored:
        own = _answer_key(t.reference_answer)
        rand = random_expected_accuracy(t, integer_support)
        guess = _majority_guess(tpl_counts[question_family(t)], own)
        if guess is None:  # family seen only once: fall back to category prior
            guess = _majority_guess(cat_counts[t.category.value], own)
        maj = rand if guess is None else (1.0 if guess == own else 0.0)
        rand_by_cat[t.category.value].append(rand)
        maj_by_cat[t.category.value].append(maj)

    def _mean(vals: list[float]) -> float:
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    all_rand = [v for vs in rand_by_cat.values() for v in vs]
    all_maj = [v for vs in maj_by_cat.values() for v in vs]

    scored_templates = {question_family(t) for t in scored}
    by_template = {}
    for tpl in sorted(scored_templates):
        counts = tpl_counts[tpl]
        n = sum(counts.values())
        answer, top = counts.most_common(1)[0]
        by_template[tpl] = {
            "n": n,
            "majority_answer": answer,
            "majority_share": round(top / n, 4),
            "answer_distribution": dict(counts.most_common()),
        }

    return {
        "n_tasks": len(scored),
        "random": {
            "overall": _mean(all_rand),
            "by_category": {k: _mean(v) for k, v in sorted(rand_by_cat.items())},
        },
        "majority": {
            "overall": _mean(all_maj),
            "by_category": {k: _mean(v) for k, v in sorted(maj_by_cat.items())},
            "by_question_family": by_template,
        },
    }


def load_accepted_tasks(dataset_id: str) -> list[BenchmarkTask]:
    init_db()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT task_json FROM tasks WHERE dataset_id = ? AND validation_status = ?",
            (dataset_id, ValidationStatus.ACCEPTED.value),
        ).fetchall()
    return [BenchmarkTask.model_validate_json(r["task_json"]) for r in rows]


def dataset_baselines(dataset_id: str) -> dict[str, Any]:
    """Baselines over every accepted task in a dataset."""
    pool = load_accepted_tasks(dataset_id)
    if not pool:
        raise ValueError(f"No validated accepted tasks found for dataset '{dataset_id}'.")
    return {"dataset_id": dataset_id, **compute_baselines(pool)}
