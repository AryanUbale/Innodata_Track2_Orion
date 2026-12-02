# SITEGUARD AI — Synthetic Industrial Visual Intelligence Benchmark

> **"Testing What AI Actually Sees."**
> Built for **InnoData Frontier AI Hackathon 2026 — Track 2: Visual Problem & Model Evaluation**.

## 1. Problem Statement & Practical Impact

Frontier multimodal AI models often generate fluent, confident descriptions of workplace photographs while silently failing on precise visual reasoning: miscounting workers, hallucinating PPE on partially occluded people, misjudging proximity to moving forklifts, or missing blocked emergency exits.

In industrial Environment, Health & Safety (EHS) monitoring, a single missed PPE violation or mislocalized worker near a forklift lane carries severe safety and compliance consequences. **SITEGUARD AI** solves the benchmark evaluation gap by building an automated, zero-leakage synthetic visual task factory with mathematically verified ground truth.

## 2. System Architecture

```mermaid
flowchart LR
    S["Seed & Config"] --> SG["2.5D Procedural Scene Engine"]
    SG --> RN["2x Supersampled Renderer + Pixel ID Mask"]
    RN --> QE["8-Category Question Engine"]
    RN --> GT["Deterministic Ground Truth Solvers"]
    QE --> IV["Independent Geometry & Visibility Validator"]
    GT --> IV
    IV -->|Accepted Tasks Only| DB["SQLite + JSONL/PNG Dataset Export"]
    DB --> EV["Blinded Model Evaluator (Gemini / OpenAI / Anthropic / Demo)"]
    EV --> AN["Error Taxonomy + Counterfactual & Occlusion Analytics"]
    AN --> UI["Next.js Research Lab Dashboard"]
```

### Core Engineering Pillars
1. **Pixel-Exact Occlusion Tracking (`renderers/scene_renderer.py`):** Every sprite is depth-sorted in 2.5D and stamped into a `1280×720` pixel ID mask. Whole-body and part-level visibility (`head`, `torso`, `hands`) are measured exactly after compositing.
2. **Counterfactual Minimal-Pair Scenes (`scene_engine/generator.py`):** Generates twin scenes from the same seed (`base`, `ppe_flipped`, `occluded`) to isolate whether models actually inspect visual evidence rather than relying on scene priors.
3. **Independent Validation Layer (`validators/independent_validator.py`):** Re-derives answers from raw scene geometry, rejects near-ties (`< 4.5%` distance margin), rejects occluded attribute checks (`head < 45%`), blocks metadata leakage, and logs a `TaskQualityReport`.
4. **Blinded Provider-Independent Evaluation (`evaluators/runner.py`):** Models receive only the PNG image and standardized JSON prompt—never scene JSON, filenames with categories, or ground truth. Demo mock runs (`is_mock=true`) are strictly isolated from live experimental findings.

## 3. Eight Visual Understanding Categories

1. **Object Counting** (`object_counting`) — Workers, forklifts, pallets on label-free images.
2. **Attribute Recognition** (`attribute_recognition`) — Helmet and high-visibility vest detection.
3. **Spatial Reasoning** (`spatial_reasoning`) — Closest worker to forklift, relative left/right positioning.
4. **Safety Violation Detection** (`safety_violation_detection`) — Missing PPE counts and blocked emergency exits.
5. **Object Relationships** (`object_relationships`) — Worker proximity to equipment/racks/pallets.
6. **Scene Understanding** (`scene_understanding`) — Safety infrastructure presence and accessibility.
7. **Occlusion & Visibility** (`occlusion_and_visibility`) — Tests honest abstention (`"Cannot be determined"`) when hands are occluded.
8. **Multi-Step Visual Reasoning** (`multi_step_reasoning`) — Joint floor-zone localization + PPE violation counting.

## 4. Quick Start

### Backend Setup
```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Configure your Google AI Studio key in `.env` at the project root:
```env
GEMINI_API_KEY=your_google_ai_studio_key_here
DEFAULT_GEMINI_MODEL=gemini-3.5-flash-lite
```

Run automated tests:
```powershell
pytest tests -v
```

Build a validated benchmark dataset via CLI:
```powershell
python cli.py build-dataset --dataset-id siteguard_v1 --scenes-per-difficulty 8 --counterfactual-groups 4
```

Run a blinded evaluation with Google Gemini:
```powershell
python cli.py evaluate --dataset-id siteguard_v1 --provider gemini --model gemini-3.5-flash-lite --max-tasks 40
```

Start the FastAPI server:
```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend Dashboard
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`.
