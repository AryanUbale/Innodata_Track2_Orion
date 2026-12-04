"""Human validation kit: are the reference answers right, and can people see them?

Two steps, independent of any model:

1. ``export_human_sheet`` draws a stratified sample of accepted tasks and writes
   a self-contained folder (images + ``index.html`` answer sheet + blank CSV).
   Reference answers are NOT included, so annotators answer blind.
2. ``score_human_answers`` takes one CSV per annotator and reports:
   * each annotator's accuracy against the reference answers,
   * pairwise agreement and Cohen's kappa between annotators,
   * majority-vote human accuracy (overall and per category),
   * "suspect" tasks where annotators agree with each other but not with the
     reference answer: likely generator/solver bugs worth inspecting.

High human accuracy plus high agreement is evidence that the reference answers
are correct and the image holds enough evidence to answer each question.
"""

from __future__ import annotations

import csv
import html
import json
import random
import shutil
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.evaluators.baselines import load_accepted_tasks
from app.evaluators.runner import parse_model_output, score_prediction
from app.schemas.task import AnswerType, BenchmarkTask

CSV_FIELDS = ["task_id", "answer"]


def _stratified_sample(tasks: list[BenchmarkTask], n: int, seed: int) -> list[BenchmarkTask]:
    rng = random.Random(seed)
    by_cat: dict[str, list[BenchmarkTask]] = defaultdict(list)
    for t in sorted(tasks, key=lambda t: t.task_id):
        by_cat[t.category.value].append(t)
    for group in by_cat.values():
        rng.shuffle(group)
    sample: list[BenchmarkTask] = []
    keys = sorted(by_cat)
    while len(sample) < n and any(by_cat[k] for k in keys):
        for k in keys:
            if by_cat[k] and len(sample) < n:
                sample.append(by_cat[k].pop())
    rng.shuffle(sample)  # don't present tasks grouped by category
    return sample


def _answer_hint(task: BenchmarkTask) -> str:
    if task.answer_type == AnswerType.INTEGER:
        return "a whole number"
    if task.choices:
        return " / ".join(task.choices)
    return "short answer"


def _input_html(i: int, task: BenchmarkTask) -> str:
    tid = html.escape(task.task_id, quote=True)
    if task.choices:
        opts = "".join(
            f'<label><input type="radio" name="q{i}" value="{html.escape(c, quote=True)}" data-task="{tid}"> {html.escape(c)}</label>'
            for c in task.choices
        )
        return f'<div class="opts">{opts}</div>'
    kind = "number" if task.answer_type == AnswerType.INTEGER else "text"
    return f'<input type="{kind}" min="0" name="q{i}" data-task="{tid}" placeholder="{html.escape(_answer_hint(task))}">'


def export_human_sheet(dataset_id: str, n: int = 100, seed: int = 7, out_dir: Path | None = None) -> Path:
    """Write a blind answer sheet for human annotators. Returns the folder path."""
    settings = get_settings()
    tasks = load_accepted_tasks(dataset_id)
    if not tasks:
        raise ValueError(f"No validated accepted tasks found for dataset '{dataset_id}'.")
    sample = _stratified_sample(tasks, n, seed)

    out = out_dir or settings.experiments_dir / f"human_eval_{dataset_id}"
    img_out = out / "images"
    img_out.mkdir(parents=True, exist_ok=True)
    src_dir = settings.data_dir / "generated" / dataset_id / "images"

    cards = []
    for i, t in enumerate(sample, start=1):
        shutil.copy2(src_dir / t.image_filename, img_out / t.image_filename)
        cards.append(
            f'<section class="card"><div class="num">{i} / {len(sample)}</div>'
            f'<img src="images/{html.escape(t.image_filename, quote=True)}" loading="lazy" alt="scene {i}">'
            f'<p class="q">{html.escape(t.question)}</p>{_input_html(i, t)}</section>'
        )

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Human validation: {html.escape(dataset_id)}</title>
<style>
body{{font:16px/1.5 system-ui,sans-serif;max-width:1000px;margin:0 auto;padding:24px;background:#f6f6f4;color:#1c1c1c}}
.card{{background:#fff;border:1px solid #ddd;border-radius:10px;padding:16px;margin:0 0 20px}}
.card img{{width:100%;border-radius:6px}} .q{{font-weight:600;font-size:18px}} .num{{color:#777;font-size:13px}}
.opts label{{display:inline-block;margin:4px 14px 4px 0;cursor:pointer}} input[type=number],input[type=text]{{font-size:16px;padding:6px;width:220px}}
.bar{{position:sticky;top:0;background:#f6f6f4;padding:10px 0;display:flex;gap:12px;align-items:center;z-index:1}}
button{{font-size:16px;padding:8px 16px;border-radius:6px;border:1px solid #333;background:#1c1c1c;color:#fff;cursor:pointer}}
</style></head><body>
<h1>Human validation: {html.escape(dataset_id)}</h1>
<p>Answer each question using <b>only what you can see in the image</b>. Don't discuss answers with other annotators.
If the question offers "Cannot be determined", use it only when the needed detail is hidden. When you finish, enter your name and click <b>Download my answers</b>.</p>
<div class="bar"><input id="who" type="text" placeholder="your name"> <button id="dl">Download my answers</button> <span id="prog"></span></div>
{''.join(cards)}
<script>
const inputs=[...document.querySelectorAll('[data-task]')];
const total={len(sample)};
function collect(){{const a={{}};for(const el of inputs){{const t=el.dataset.task;
 if(el.type==='radio'){{if(el.checked)a[t]=el.value;}}else if(el.value.trim()!=='')a[t]=el.value.trim();}}return a;}}
function upd(){{document.getElementById('prog').textContent=Object.keys(collect()).length+' / '+total+' answered';}}
inputs.forEach(el=>el.addEventListener('input',upd));upd();
document.getElementById('dl').onclick=()=>{{const a=collect();
 const who=(document.getElementById('who').value||'annotator').replace(/[^A-Za-z0-9_-]/g,'_');
 const esc=v=>'"'+String(v).replace(/"/g,'""')+'"';
 const rows=['task_id,answer',...Object.entries(a).map(([t,v])=>esc(t)+','+esc(v))];
 const b=new Blob([rows.join('\\n')],{{type:'text/csv'}});const l=document.createElement('a');
 l.href=URL.createObjectURL(b);l.download='answers_'+who+'.csv';l.click();}};
</script></body></html>"""
    (out / "index.html").write_text(page, encoding="utf-8")

    with (out / "answers_template.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(CSV_FIELDS)
        for t in sample:
            w.writerow([t.task_id, ""])
    (out / "sample.json").write_text(
        json.dumps({"dataset_id": dataset_id, "seed": seed, "task_ids": [t.task_id for t in sample]}, indent=2),
        encoding="utf-8",
    )
    return out


def _read_answers(path: Path) -> dict[str, str]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return {
            row["task_id"].strip(): row["answer"].strip()
            for row in csv.DictReader(f)
            if row.get("task_id") and (row.get("answer") or "").strip()
        }


def _normalize(answer: str, task: BenchmarkTask) -> Any:
    parsed, _ = parse_model_output(json.dumps({"answer": answer}), task)
    return parsed


def _cohen_kappa(a: list[str], b: list[str]) -> float | None:
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    if pe >= 1.0:
        return 1.0 if po == 1.0 else None
    return round((po - pe) / (1 - pe), 4)


def score_human_answers(dataset_id: str, answer_files: list[Path]) -> dict[str, Any]:
    """Score annotator CSVs against reference answers and each other."""
    tasks = {t.task_id: t for t in load_accepted_tasks(dataset_id)}
    if not tasks:
        raise ValueError(f"No validated accepted tasks found for dataset '{dataset_id}'.")

    annotators: dict[str, dict[str, Any]] = {}
    for path in answer_files:
        name = path.stem.removeprefix("answers_")
        raw = _read_answers(path)
        annotators[name] = {tid: _normalize(ans, tasks[tid]) for tid, ans in raw.items() if tid in tasks}

    def key(v: Any) -> str:
        return str(v).strip().lower()

    per_annotator = {}
    for name, ans in annotators.items():
        scores = [score_prediction(v, tasks[tid])[1] for tid, v in ans.items()]
        per_annotator[name] = {
            "answered": len(scores),
            "accuracy": round(sum(scores) / len(scores), 4) if scores else None,
        }

    pairwise = []
    for (n1, a1), (n2, a2) in combinations(sorted(annotators.items()), 2):
        common = sorted(set(a1) & set(a2))
        x = [key(a1[t]) for t in common]
        y = [key(a2[t]) for t in common]
        pairwise.append({
            "annotators": [n1, n2],
            "n": len(common),
            "agreement": round(sum(i == j for i, j in zip(x, y)) / len(common), 4) if common else None,
            "cohen_kappa": _cohen_kappa(x, y),
        })

    all_ids = sorted(set().union(*[set(a) for a in annotators.values()])) if annotators else []
    maj_scores: list[float] = []
    by_cat: dict[str, list[float]] = defaultdict(list)
    suspects = []
    for tid in all_ids:
        votes = [annotators[n][tid] for n in annotators if tid in annotators[n] and annotators[n][tid] is not None]
        if not votes:
            continue
        counts = Counter(key(v) for v in votes)
        top, top_n = counts.most_common(1)[0]
        vote_value = next(v for v in votes if key(v) == top)
        ok = score_prediction(vote_value, tasks[tid])[1]
        maj_scores.append(ok)
        by_cat[tasks[tid].category.value].append(ok)
        if not ok and len(votes) >= 2 and top_n / len(votes) > 0.5:
            suspects.append({
                "task_id": tid,
                "question": tasks[tid].question,
                "reference_answer": tasks[tid].reference_answer,
                "human_majority": vote_value,
                "votes": dict(counts),
            })

    result = {
        "dataset_id": dataset_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "n_annotators": len(annotators),
        "n_tasks": len(maj_scores),
        "per_annotator": per_annotator,
        "pairwise_agreement": pairwise,
        "majority_vote_accuracy": round(sum(maj_scores) / len(maj_scores), 4) if maj_scores else None,
        "majority_vote_by_category": {k: round(sum(v) / len(v), 4) for k, v in sorted(by_cat.items())},
        "suspect_reference_answers": suspects,
    }
    out = get_settings().experiments_dir / f"human_eval_{dataset_id}" / "human_scores.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return result


def load_human_scores(dataset_id: str) -> dict[str, Any] | None:
    path = get_settings().experiments_dir / f"human_eval_{dataset_id}" / "human_scores.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
