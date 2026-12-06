# SiteGuard AI: Submission Guide (Track 2: Visual Problem & Model Evaluation)

This page lists each of the required deliverables and where to find it in this repository.

- **Live demo:** https://track2temp.vercel.app
- **Code:** https://github.com/rayyanshk03/site-guard-ai

## 1. Runnable source code
- Setup and run instructions: [README.md §7 Quick Start](README.md) (backend, frontend, CLI pipeline).
- One-command run: `docker compose up --build -d` ([docker-compose.yml](docker-compose.yml)), see README §9.
- The CLI pipeline (generate, validate, evaluate) can run without the UI (README §7.4).
- Demo mode works without any API key. Set `GEMINI_API_KEY` for live model runs.

## 2. Sample outputs (generated tasks and model findings)
- Generated tasks with images: [datasets/sample/](datasets/sample/) (60 tasks in `tasks.jsonl`, 45 images).
- Full dataset manifests: [datasets/manifests/siteguard_v2.json](datasets/manifests/siteguard_v2.json) (210 scenes; 1,890 candidate questions, 1,461 accepted after validation).
- Model predictions and scores: [deploy/huggingface/demo_runs/](deploy/huggingface/demo_runs/) (clean, blind and CCTV runs of Gemini 3.5 Flash-Lite, 150 tasks each).
- Findings on model strengths and weaknesses: [docs/RESEARCH_REPORT.md](docs/RESEARCH_REPORT.md), [docs/generated_report.md](docs/generated_report.md), README §3.

**Headline findings (Gemini 3.5 Flash-Lite, 150 stratified tasks):**

| Measure | Result |
| --- | --- |
| Accuracy with image | 74.0% (95% bootstrap CI 66–81%) |
| Majority-answer / random baseline | 52.0% / 35.7% |
| Blind (no image) | 37.3%, so +36.7 points come from vision |
| CCTV-degraded images | 68.7% (−5.3 points) |
| Easy vs hard | 82% vs 60% |
| Strongest / weakest skill | Object counting 88.9% / safety violations 50.0% |
| Counterfactual: worker hidden | −5.8 points (clean), −9.2 points (CCTV) |

## 3. Validation evidence
- **Independent answer checking:** each question's answer is re-derived from the renderer's ground truth by a separate validator, never by the model under test (README §6).
- **Quality audit:** 429 of 1,890 candidate questions were rejected. Reasons are logged per task (for example answer-prior balancing 183, worker on zone boundary 81, near-tie spatial distance 52). They can be browsed in Benchmark Explorer → "Rejected (Quality Audit)".
- **Controls:** blind run, random and majority-answer baselines, CCTV degradation, counterfactual triplets, and an occlusion honesty test.
- **Automated tests:** `cd backend && pytest`, giving 53 passed. They cover scene generation, validation, scoring, baselines, the image inspector, real-photo validation and the human baseline.
- **Failure cases:** a per-task error taxonomy for every run (spatial reasoning 20%, multi-step 18.3%, occlusion 18.3% of errors), viewable in Model Comparison → Inspect Predictions.
- **Manual fixes documented:** malformed model JSON is repaired automatically (trailing commas, comments, unquoted keys) with one retry. Model bounding boxes are mapped from the unpadded photo back to the display canvas. Large uploads are resized in the browser to stay within the proxy size limit.

## 4. Technical explanation
- Architecture and design decisions: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and README §2, §4–6.
- **Why synthetic 2.5D scenes:** pixel-exact ground truth, controllable difficulty and occlusion, no licensing or label noise (README §2).
- **Task variation:** 8 skill families × 3 difficulty tiers × environments and lighting, plus counterfactual triplets (base / PPE-flipped / occluded) that change exactly one factor.
- **Model choices:** Google Gemini 3.5 Flash-Lite (primary, fast and low cost) and Gemini 3.5 Flash. OpenAI and Anthropic adapters are included.
- **Reused components:** FastAPI, Pydantic, Pillow, NumPy, google-genai, Next.js, React, Tailwind CSS.
- **Tools used:** AI coding assistants (Claude Code) were used during development.
- **Assumptions and limitations:** synthetic scenes do not capture every real-camera effect. This is addressed with CCTV degradation, the real-photo Image Inspector and the sim-to-real validation page (README §12).

## 5. Walkthrough demo
- Video: **[add YouTube link]**
- Script: [docs/DEMO_VIDEO_SCRIPT.md](docs/DEMO_VIDEO_SCRIPT.md)
