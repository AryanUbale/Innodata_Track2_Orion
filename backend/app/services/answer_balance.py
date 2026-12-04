"""Answer-prior balancing: stop a benchmark from being solvable by guessing.

Procedurally generated scenes produce skewed answers (e.g. "Is the exit
obstructed?" came out "Yes" 81% of the time). A model can then score well by
always answering the common case without looking at the image.

After validation, tasks are grouped into **question families**: tasks whose
question text is identical once marker labels like ``[A]`` are removed. Within
a family, the most common answers are downsampled until no single answer
exceeds ``target_share(k) = min(0.55, 1/k + 0.15)``, where ``k`` is the number
of distinct answers in the family (binary → 55%, 3-way → 48%, 4-way → 40%).

Downsampled tasks are not deleted. They are marked rejected with the reason
``answer_prior_balancing``, so the quality report shows exactly what was removed
and why. Counterfactual tasks are never dropped, so minimal-pair triplets stay intact.
"""

from __future__ import annotations

import random
import re
from collections import Counter, defaultdict
from typing import Any

from app.schemas.task import BenchmarkTask, ValidationStatus

BALANCE_REJECTION_REASON = "answer_prior_balancing"
MAX_SHARE_CEILING = 0.55
SHARE_SLACK = 0.15

_MARKER = re.compile(r"\[[A-Za-z0-9]{1,3}\]")


def question_family(task: BenchmarkTask) -> str:
    """Group key a model can actually see: the question text with markers removed."""
    return " ".join(_MARKER.sub("[X]", task.question).split()).lower()


def answer_key(task: BenchmarkTask) -> str:
    return str(task.reference_answer).strip().lower()


def target_share(k: int) -> float:
    return min(MAX_SHARE_CEILING, 1.0 / max(2, k) + SHARE_SLACK)


def _cap_for(counts: Counter, share: float) -> int | None:
    """Largest per-answer cap at which no answer exceeds ``share`` of the family."""
    for cap in range(max(counts.values()), 0, -1):
        kept = sum(min(c, cap) for c in counts.values())
        if kept and cap / kept <= share + 1e-9:
            return cap
    return None


def _difficulty_round_robin(tasks: list[BenchmarkTask]) -> list[BenchmarkTask]:
    """Interleave by difficulty so downsampling keeps the easy/medium/hard mix."""
    by_diff: dict[str, list[BenchmarkTask]] = defaultdict(list)
    for t in tasks:
        by_diff[t.difficulty.value].append(t)
    order: list[BenchmarkTask] = []
    keys = sorted(by_diff)
    while any(by_diff[k] for k in keys):
        for k in keys:
            if by_diff[k]:
                order.append(by_diff[k].pop(0))
    return order


def balance_answer_priors(tasks: list[BenchmarkTask], seed: int = 2026) -> dict[str, Any]:
    """Downsample over-represented answers in place. Returns a per-family audit."""
    rng = random.Random(seed)
    families: dict[str, list[BenchmarkTask]] = defaultdict(list)
    for t in tasks:
        if t.validation.status == ValidationStatus.ACCEPTED:
            families[question_family(t)].append(t)

    audit: dict[str, Any] = {}
    for fam in sorted(families):
        members = families[fam]
        before = Counter(answer_key(t) for t in members)
        k = len(before)
        share = target_share(k)
        cap = _cap_for(before, share) if k >= 2 else None

        dropped = 0
        if cap is not None:
            by_answer: dict[str, list[BenchmarkTask]] = defaultdict(list)
            for t in sorted(members, key=lambda t: t.task_id):
                by_answer[answer_key(t)].append(t)
            for ans in sorted(by_answer):
                group = by_answer[ans]
                if len(group) <= cap:
                    continue
                protected = [t for t in group if t.is_counterfactual]
                droppable = [t for t in group if not t.is_counterfactual]
                rng.shuffle(droppable)
                keep_n = max(0, cap - len(protected))
                for t in _difficulty_round_robin(droppable)[keep_n:]:
                    t.validation.status = ValidationStatus.REJECTED
                    t.validation.rejection_reasons.append(BALANCE_REJECTION_REASON)
                    dropped += 1

        after = Counter(answer_key(t) for t in members if t.validation.status == ValidationStatus.ACCEPTED)
        n_after = sum(after.values())
        audit[fam] = {
            "n_before": len(members),
            "n_after": n_after,
            "dropped": dropped,
            "target_max_share": round(share, 4),
            "majority_share_before": round(max(before.values()) / len(members), 4),
            "majority_share_after": round(max(after.values()) / n_after, 4) if n_after else None,
            "answers_before": dict(before.most_common()),
            "answers_after": dict(after.most_common()),
            "degenerate_single_answer": k < 2,
        }
    return audit
