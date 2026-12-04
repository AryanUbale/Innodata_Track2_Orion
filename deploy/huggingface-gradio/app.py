"""SiteGuard AI backend for a Hugging Face *Gradio* Space (no Docker needed).

On start it pulls the public GitHub repo, rebuilds the siteguard_v2 dataset
from its seed, loads the saved Gemini runs, then serves the FastAPI backend
on port 7860, which is the port Hugging Face exposes for Gradio Spaces.
"""

import os
import subprocess
import sys
from pathlib import Path

REPO = os.environ.get("SITEGUARD_REPO", "https://github.com/AryanUbale/track2_temp.git")
HERE = Path(__file__).resolve().parent
SRC = HERE / "src"
RUNTIME = HERE / "runtime"

if not SRC.exists():
    subprocess.run(["git", "clone", "--depth", "1", REPO, str(SRC)], check=True)

for d in ("datasets", "experiments", "data"):
    (RUNTIME / d).mkdir(parents=True, exist_ok=True)
os.environ.setdefault("SITEGUARD_DATA_DIR", str(RUNTIME / "datasets"))
os.environ.setdefault("SITEGUARD_EXPERIMENTS_DIR", str(RUNTIME / "experiments"))
os.environ.setdefault("SITEGUARD_DB_PATH", str(RUNTIME / "data" / "siteguard.db"))
os.environ.setdefault("SITEGUARD_ENVIRONMENT", "production")

backend = SRC / "backend"
os.chdir(backend)
sys.path.insert(0, str(backend))

if not (RUNTIME / "datasets" / "generated" / "siteguard_v2" / "tasks.jsonl").exists():
    from app.services.dataset_factory import build_dataset

    build_dataset(
        dataset_id="siteguard_v2",
        name="SiteGuard v2 (balanced, confusers)",
        scenes_per_difficulty=60,
        counterfactual_groups=10,
        base_seed=2026,
        balance_answers=True,
    )
    subprocess.run(
        [sys.executable, str(SRC / "deploy" / "huggingface" / "seed_demo_runs.py"),
         str(SRC / "deploy" / "huggingface" / "demo_runs")],
        check=True,
    )

import uvicorn  # noqa: E402

uvicorn.run("app.main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "7860")), proxy_headers=True)
