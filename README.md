# SITEGUARD AI — Synthetic Industrial Visual Intelligence Benchmark

> **"Testing What AI Actually Sees."**
> Built for **InnoData AI Hackathon 2026 — Track 2: Visual Problem & Model Evaluation**.

[![Live Demo](https://img.shields.io/badge/Live%20Lab-Vercel%20%2B%20Railway-2563eb?style=flat-square)](https://track2temp-eawyy4jq9-rayyanshaikh5786-1970s-projects.vercel.app)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776ab?style=flat-square)](backend/requirements.txt)
[![Next.js](https://img.shields.io/badge/Frontend-Next.js-000000?style=flat-square)](frontend/package.json)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?style=flat-square)](backend/app/main.py)

**SITEGUARD AI** is an automated synthetic benchmark factory and blinded multimodal evaluation lab for **industrial workplace safety vision**. It procedurally renders 2.5D warehouse, loading-dock, and factory-floor scenes with pixel-exact occlusion masks, synthesizes tasks across eight visual-reasoning categories, independently verifies every reference answer from raw geometry (never via an LLM), and evaluates frontier multimodal models under a strictly blinded protocol.

**Quick Links:** [Live Dashboard](https://track2temp-eawyy4jq9-rayyanshaikh5786-1970s-projects.vercel.app) · [Key Findings](#3-key-empirical-findings-siteguard_v2) · [Architecture](#4-pipeline-architecture) · [Independent Validation](#6-how-reference-answers-are-established--validated) · [Quick Start](#7-quick-start) · [Deployment](#9-deployment) · [Docs](docs/ARCHITECTURE.md)

---

## 1. Domain & Why Visual Errors Matter

Frontier vision-language models sound fluent when captioning workplace photos, yet frequently fail precise spatial, quantitative, and compliance-critical reasoning:

- Miscounting workers partially hidden behind storage racks or pallets
- Hallucinating hard hats or high-visibility vests when a worker wears a look-alike knit cap or plain yellow shirt
- Misjudging which worker is closest to a moving forklift in 2.5D depth
- Missing low-profile obstructions inside an emergency exit floor clearance zone
- Guessing confidently instead of abstaining (`"Cannot be determined"`) when a worker's hands are occluded

In industrial **Environment, Health & Safety (EHS)** monitoring, these errors directly affect hazard detection, PPE compliance auditing, and incident prevention. **SITEGUARD AI** isolates genuine visual perception from language-prior guessing through deterministic synthetic generation, counterfactual minimal pairs, and non-visual baselines.

---

## 2. Why Synthetic 2.5D Scenes Instead of Web-Scraped Photos?

| Limitation of Scraped Datasets | How SITEGUARD AI Solves It |
| --- | --- |
| Web-scale memorization & data contamination | Fresh deterministic scenes generated from numeric seeds (`scene_engine/generator.py`) |
| Noisy or subjective human bounding/attribute labels | Mathematically exact coordinates, floor zones, and `1280×720` pixel ID masks |
| Impossible to isolate a single visual variable | **Counterfactual triplets** (`base`, `ppe_flipped`, `occluded`) sharing identical layouts |
| Unbalanced yes/no or count priors | Per-family **answer balancing** caps dominant answers before evaluation |
| Unknown visibility of occluded body parts | Exact per-part pixel ratios (`whole`, `head`, `torso`, `hands`) |

---

## 3. Key Empirical Findings (`siteguard_v2`)

Evaluated on `siteguard_v2` (**210 scenes**, **1,461 independently accepted tasks** out of 1,890 generated; **77.3%** acceptance rate) across **150-task** stratified slices (`docs/generated_report.md`):

### Model vs. Non-Visual Baselines & Camera Realism

| Run | Model | Input Mode | Tasks | Accuracy | Random | Majority | Lift vs. Majority |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| `v2_flashlite` | `gemini/gemini-3.5-flash-lite` | Clean image | 150 | **74.0%** | 35.7% | 52.0% | **+22.0 pts** |
| `v2_flashlite_cctv` | `gemini/gemini-3.5-flash-lite` | `cctv` degraded | 150 | **68.7%** | 35.7% | 52.0% | **+16.7 pts** |
| `v2_flashlite_blind` | `gemini/gemini-3.5-flash-lite` | Blind (no image) | 150 | **37.3%** | 35.7% | 52.0% | **-14.7 pts** |

### Diagnosed Strengths & Weaknesses

- **Proven Visual Dependence (`+36.7 pts`):** Accuracy drops from **74.0%** (with image) to **37.3%** (question only, no image)—confirming the benchmark cannot be solved from text priors alone.
- **Look-Alike PPE Confusers (`-37 pts`):** On PPE attribute questions, accuracy falls from **73%** (no look-alikes) to **36%** when a worker wears a yellow knit cap or plain hi-vis shirt (`docs/generated_report.md`).
- **Scene Clutter Scaling (`-24 pts`):** Accuracy declines from **83%** (`<= 11` objects) and **85%** (`12–16` objects) down to **59%** in dense scenes (`23+` objects).
- **Camera-Realism Drop (`-5.3 pts`):** Applying simulated `cctv` degradation (blur, JPEG compression, sensor noise, low light, downscaling) reduces accuracy from **74.0%** to **68.7%** on the exact same tasks.
- **Compositional & Clearance Blindness:** Detailed qualitative analysis in [`docs/RESEARCH_REPORT.md`](docs/RESEARCH_REPORT.md) also documents failures in multi-step zone+PPE binding (`multi_step_reasoning`) and floor clearance-zone checks (`safety_violation_detection`).

---

## 4. Pipeline Architecture

```mermaid
flowchart TD
    A["Seed + Difficulty + Environment"] --> B["2.5D Layout Generator + Counterfactual Triplets"]
    B --> C["2x Supersampled Sprite Renderer"]
    C --> D["Depth-Sorted Compositor + 1280x720 Pixel ID Mask"]
    D --> E["SceneRepresentation JSON + Clean / Marked PNGs"]
    E --> F["8-Category Question Engine"]
    E --> G["Deterministic Ground-Truth Solvers"]
    F --> H["Independent Validation Layer (Raw Primitives & Masks)"]
    G --> H
    H -->|Accepted| I["Answer-Prior Balancing + SQLite / JSONL / ZIP"]
    H -->|Rejected| J["TaskQualityReport Audit Log"]
    I --> K["Durable Background Job Queue"]
    K --> L["Blinded Evaluation Runner (PNG + JSON Prompt Only)"]
    L --> M["Adapters: Gemini / OpenAI / Anthropic / Mock"]
    M --> N["Error Taxonomy + Bootstrap CIs + Non-Visual Baselines"]
    N --> O["FastAPI API + Next.js Research Lab"]
```

### Core Engineering Components

1. **Pixel-exact occlusion tracking** ([`scene_renderer.py`](backend/app/renderers/scene_renderer.py)) — renders depth-sorted sprites at 2× supersampling and stamps an integer object/part ID buffer (`1280×720`) to measure `visible_pixels / unoccluded_pixels` for `whole`, `head`, `torso`, and `hands`.
2. **Counterfactual minimal pairs** ([`scene_engine/generator.py`](backend/app/scene_engine/generator.py)) — generates `base`, `ppe_flipped`, and `occluded` scene triplets from identical layouts so accuracy deltas isolate PPE flips and foreground occlusion.
3. **Blinded evaluation protocol** ([`evaluators/runner.py`](backend/app/evaluators/runner.py)) — models receive only the PNG image and standardized JSON prompt (`temperature = 0.0`). Scene IDs, categories, difficulty, and ground truth never reach the model. `parse_model_output()` normalizes markdown fences, word numbers (`"three"` → `3`), boolean synonyms, and `[A]` marker prefixes so formatting quirks aren't misclassified as visual failures.
4. **Durable background job orchestration** ([`services/jobs.py`](backend/app/services/jobs.py)) — dataset synthesis and evaluations return HTTP `202` with a `job_id` persisted in SQLite, surviving client disconnects and page refreshes.

---

## 5. Eight Visual Understanding Capabilities

| Category | What It Tests | Example Evidence |
| --- | --- | --- |
| `object_counting` | Counting workers, forklifts, and pallets on clean (unlabeled) images | Visible instances (`whole >= 0.20`) |
| `attribute_recognition` | Helmet and high-visibility vest detection on marked workers `[A]`, `[B]` | Head/torso visibility + PPE confuser resistance |
| `spatial_reasoning` | Closest worker to forklift, relative left/right positioning | Euclidean 2.5D coordinates with near-tie rejection |
| `safety_violation_detection` | Missing PPE counts and blocked emergency exit clearance zones | Floor-zone IoU overlap & proximity checks |
| `object_relationships` | Nearest equipment/rack/pallet relationships for target workers | Floor-plane proximity margins |
| `scene_understanding` | Safety-infrastructure presence & fire extinguisher accessibility | Occluder overlap & visibility masks |
| `occlusion_and_visibility` | Honest abstention (`"Cannot be determined"`) when hands/PPE are hidden | Part visibility (`< 0.18` occluded vs `>= 0.40` clear) |
| `multi_step_reasoning` | Joint floor-zone localization + PPE violation counting | Forklift lane membership ∧ PPE status |

---

## 6. How Reference Answers Are Established & Validated

Every task passes through **five layers of verification** independent of any evaluated model:

1. **Deterministic Ground-Truth Solvers ([`ground_truth/solvers.py`](backend/app/ground_truth/solvers.py)):** Reference answers are computed mathematically from `SceneRepresentation` coordinates, floor-zone polygons, and pixel visibility masks.
2. **Independent Validation Layer ([`validators/independent_validator.py`](backend/app/validators/independent_validator.py)):** Re-derives expected answers **directly from raw scene primitives** without calling `solvers.py`. Automatically rejects ambiguous tasks (e.g., near-tie forklift distances `< 4.5%`, zone-edge workers `< 1.5%`, horizontal alignment `< 7%`, occluded head/torso `< 45%`, and partial object slivers) and logs a full `TaskQualityReport`.
3. **Answer-Prior Balancing ([`services/answer_balance.py`](backend/app/services/answer_balance.py)):** Groups tasks by visible question family (stripping `[A]`-style markers) and downsamples over-represented answers so no single choice exceeds `55%` (binary), `48%` (3-way), or `40%` (4-way), while keeping counterfactual triplets untouched.
4. **Visual Confusers & Camera-Realism Stress Tests ([`renderers/perturbations.py`](backend/app/renderers/perturbations.py)):** Medium/hard scenes inject look-alike items (yellow knit cap with no brim, plain hi-vis shirt with no reflective stripes, hand-occluding boxes, extinguisher-blocking cargo) and support evaluating the exact same tasks under `blur`, `jpeg`, `noise`, `lowlight`, `lowres`, or combined `cctv` degradations.
5. **Non-Visual Baselines & Human Validation Kit ([`baselines.py`](backend/app/evaluators/baselines.py), [`human_eval.py`](backend/app/evaluators/human_eval.py)):** Scores `random`, `majority`, and `--blind` (text-only) baselines on the exact task pool, and exports blind HTML annotation sheets (`human-export` / `human-score`) to measure human accuracy, Cohen's $\kappa$, and suspect-task flags.

---

## 7. Quick Start

### Prerequisites
- **Python 3.12+**
- **Node.js 20+** (22 recommended)
- Optional: a **Google AI Studio (`GEMINI_API_KEY`)**, OpenAI, or Anthropic API key for live evaluations (or use `mock_demo` for zero-cost offline testing)

### 7.1 Configure Environment

Create `.env` at the repository root from [`.env.example`](.env.example):

```bash
cp .env.example .env
```

Add at least one provider key to `.env` (never commit real keys):

```env
GEMINI_API_KEY=your_google_ai_studio_key
DEFAULT_GEMINI_MODEL=gemini-3.5-flash-lite
```

### 7.2 Run the Backend

**macOS / Linux:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

- Health check: `http://localhost:8000/api/health`
- Provider readiness: `http://localhost:8000/api/settings/status`
- Interactive API docs: `http://localhost:8000/docs`

### 7.3 Run the Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. The Next.js dashboard calls same-origin `/api` and `/static` routes, automatically proxied to `http://127.0.0.1:8000` via [`next.config.ts`](frontend/next.config.ts) (`API_PROXY_TARGET`).

### 7.4 Run the CLI Pipeline Directly

```bash
cd backend

# 1. Generate and independently validate a benchmark dataset
python cli.py build-dataset --dataset-id siteguard_v1 --scenes-per-difficulty 8 --counterfactual-groups 4

# 2. Inspect non-visual random & majority baselines
python cli.py baselines --dataset-id siteguard_v1

# 3. Run blinded evaluation (or --provider mock_demo without an API key)
python cli.py evaluate --dataset-id siteguard_v1 --provider gemini --max-tasks 40
python cli.py evaluate --dataset-id siteguard_v1 --provider gemini --max-tasks 40 --blind
python cli.py evaluate --dataset-id siteguard_v1 --provider gemini --max-tasks 40 --perturb cctv

# 4. Generate an empirical markdown report
python cli.py report --dataset-id siteguard_v1 --out-file ../docs/generated_report.md

# 5. Optional: Human validation sheet & inter-annotator scoring
python cli.py human-export --dataset-id siteguard_v1 --n 100
python cli.py human-score --dataset-id siteguard_v1 answers_alice.csv answers_bob.csv
```

> **Inspecting without running generation:** A stratified 60-task sample (`tasks.jsonl` + PNGs) is committed in [`datasets/sample/`](datasets/sample/README.md).

---

## 8. Testing

```bash
# Backend test suite (from repo root)
python -m pytest backend/tests -q

# Frontend typecheck & production build
cd frontend
npx tsc --noEmit
npm run build
```

Test coverage across [`backend/tests/`](backend/tests) includes deterministic scene reproducibility, golden ground truth, independent validator rejection paths, counterfactual invariance, answer balancing, non-visual baselines, difficulty curves, perturbations, human evaluation scoring, durable job lifecycle, SQL pagination, identifier safety, and optional `SITEGUARD_API_KEY` write protection.

---

## 9. Deployment

### Option A: Docker Compose (Single Host / Local Production)

```bash
cp .env.example .env   # add GEMINI_API_KEY
docker compose up --build -d
docker compose ps
```

- Dashboard: `http://localhost:3000` (proxies `/api` and `/static` internally to `backend:8000`)
- Backend: `http://localhost:8000`
- Persistent bind mounts: `./datasets`, `./experiments`, and `./data/siteguard.db` survive container rebuilds.
- For a public tunnel on Windows, see [`scripts/public-demo.ps1`](scripts/public-demo.ps1).

### Option B: Split Hosting (Vercel Frontend + Railway Backend)

1. **Railway (Backend):** Deploy `backend/Dockerfile` and configure service **Variables**:
   - `GEMINI_API_KEY=<your-key>` (and/or `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`)
   - `SITEGUARD_ENVIRONMENT=production`
   - `SITEGUARD_CORS_ORIGINS=https://your-frontend-domain.vercel.app`
   - Optional quota protection: `SITEGUARD_API_KEY=<secret>` (locks `POST` write endpoints behind `X-API-Key` while keeping read-only dashboard views open)
   - Optional persistent storage: attach a Railway Volume and set `SITEGUARD_DATA_DIR`, `SITEGUARD_EXPERIMENTS_DIR`, and `SITEGUARD_DB_PATH` inside the mount path.
2. **Vercel (Frontend):** Deploy `frontend/` and set `API_PROXY_TARGET=https://your-railway-backend.up.railway.app` (or `NEXT_PUBLIC_API_URL` for direct browser calls).

### Option C: Hugging Face Spaces

Pre-configured deployment templates that rebuild `siteguard_v2` and preload saved Gemini evaluation runs are included in [`deploy/huggingface/`](deploy/huggingface/README.md) (Docker Space) and [`deploy/huggingface-gradio/`](deploy/huggingface-gradio/README.md).

---

## 10. API Overview

Expensive synthesis and evaluation endpoints return **HTTP 202** with a durable `job_id` handle. Full schemas and examples are in [`docs/API.md`](docs/API.md).

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Liveness/readiness, SQLite check, active jobs |
| `GET` | `/api/settings/status` | Redacted provider readiness (`configured` booleans) & storage paths |
| `GET` | `/api/overview` | Dataset, task, and evaluation dashboard aggregates |
| `GET` | `/api/datasets` | Dataset registry and validation quality reports |
| `POST` | `/api/datasets/build` | Queue dataset synthesis → `job_id` |
| `GET` | `/api/datasets/{id}/baselines` | `random` and `majority` baselines per category/template |
| `GET` | `/api/datasets/{id}/export` | Download portable dataset ZIP |
| `GET` | `/api/tasks` | SQL-paginated task explorer (`limit`, `offset`, filters, `search`) |
| `POST` | `/api/scenes/preview` | Render a single deterministic scene + manifest |
| `GET` | `/api/evaluations` | Completed evaluation run summaries |
| `POST` | `/api/evaluations/run` | Queue a blinded evaluation (`blind`, `perturbation`) → `job_id` |
| `GET` | `/api/evaluations/{run_id}` | Summary + per-task prediction & evidence inspector |
| `GET` | `/api/jobs/{job_id}` | Background job status, progress, and result |
| `POST` | `/api/inspect/image` | Upload your own photo (base64) and run the eight safety checks with a chosen model; returns detections, PPE status, violations |
| `GET` | `/api/analytics/insights` | Empirical findings grounded in non-mock persisted runs |

---

## 11. Repository Layout

```text
site-guard-ai/
├─ backend/
│  ├─ app/
│  │  ├─ api/             # FastAPI REST routes + job endpoints
│  │  ├─ analytics/       # Evidence-grounded markdown & dashboard insights
│  │  ├─ core/            # Settings, logging, rate limiting, API-key guard
│  │  ├─ database/        # SQLite schema (WAL mode), indexes, job state
│  │  ├─ evaluators/      # Blinded runner, parser, baselines, human eval
│  │  ├─ ground_truth/    # Deterministic geometry & visibility solvers
│  │  ├─ model_adapters/  # Gemini / OpenAI / Anthropic / isolated mock_demo
│  │  ├─ question_engine/ # 8-category task generation
│  │  ├─ renderers/       # 2.5D compositor, pixel ID masks, CCTV perturbations
│  │  ├─ scene_engine/    # Procedural layouts, confusers & counterfactual triplets
│  │  ├─ services/        # Dataset factory, answer balancing, job worker pool
│  │  └─ validators/      # Independent verification from raw scene primitives
│  ├─ tests/              # 6 automated pytest suites
│  ├─ cli.py              # Typer CLI for build, evaluate, baselines, human-eval, report
│  ├─ Dockerfile
│  └─ requirements.txt
├─ frontend/
│  ├─ src/
│  │  ├─ app/             # Next.js shell, hash routing, security headers
│  │  ├─ components/      # AppShell, BboxOverlayImage, MetricBar, UI primitives
│  │  ├─ features/        # 7 views: Overview, Scene Factory, Explorer, Eval Lab, Comparison, Insights, Settings
│  │  └─ services/        # Typed API client & job polling
│  └─ Dockerfile
├─ datasets/
│  ├─ manifests/          # Committed manifests (siteguard_v1, siteguard_v2, siteguard_lab_v1)
│  └─ sample/             # 60-task browsable sample (tasks.jsonl + PNGs)
├─ deploy/                # Hugging Face Docker Space & Gradio launcher + demo runs
├─ docs/                  # Architecture, API, Research Report, Demo Guide, Video Script
├─ scripts/               # Public demo tunnel helper (Windows)
├─ docker-compose.yml
└─ .env.example
```

---

## 12. Security, Limitations & Documentation

- **Security:** Provider keys live strictly on the server (`.env` / platform secrets) and are never exposed to the browser. Dataset and run IDs are validated against path traversal, write endpoints support `SITEGUARD_API_KEY` + per-client rate limiting, and `mock_demo` runs are tagged `is_mock=true` and excluded from live research findings.
- **Limitations:** Procedurally rendered 2.5D scenes enable pixel-exact occlusion masks and counterfactual twins, but do not capture all real-world CCTV artifacts (clothing wrinkles, lens distortion, extreme motion blur); separate domain-transfer validation on real plant footage is still recommended before production deployment.

### Further Reading
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — runtime topology, data model, and engineering design
- [`docs/API.md`](docs/API.md) — full REST endpoint and job-polling reference
- [`docs/RESEARCH_REPORT.md`](docs/RESEARCH_REPORT.md) — qualitative failure analysis, category breakdowns, and counterfactual findings
- [`docs/generated_report.md`](docs/generated_report.md) — empirical `siteguard_v2` baseline, blind, and CCTV tables
- [`docs/DEMO_GUIDE.md`](docs/DEMO_GUIDE.md) & [`docs/VIDEO_SCRIPT.md`](docs/VIDEO_SCRIPT.md) — live demo runbook and walkthrough script
- [`docs/HACKATHON_PRESENTATION.md`](docs/HACKATHON_PRESENTATION.md) — 60-second pitch and technical Q&A
