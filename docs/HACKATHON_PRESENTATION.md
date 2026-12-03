# SITEGUARD AI — Hackathon Presentation & Demo Guide

## 1. 60-Second Pitch
> "Frontier AI models sound confident describing workplace photos—until you test whether they can count workers behind racks, spot a missing helmet inside a forklift lane, or admit when a worker's hands are hidden. **SITEGUARD AI** is an automated synthetic benchmark factory for industrial safety. Using 2.5D procedural rendering, pixel-exact occlusion masks, counterfactual twin scenes, and an independent validation engine, we test what multimodal models *actually* see."

## 2. Live Demo Sequence (4 Minutes)
1. **Overview Dashboard (`/`):** Show total generated scenes, verified tasks, and task distribution across all 8 categories and 3 difficulty levels.
2. **Scene Factory:** Change seed & lighting (`normal` -> `dim`), click **Render Preview Scene**, expand Structured Scene JSON to show pixel-exact `region_visibility` (`head`, `torso`, `hands`).
3. **Benchmark Explorer:** Filter by `Accepted Only` vs `Rejected (Quality Audit)` to demonstrate how the independent validator automatically rejects ambiguous occlusions and near-ties. Toggle **Evidence Bounding Boxes**.
4. **Model Eval Lab & Comparison:** Start a real Gemini evaluation. Point out the **202 job handle** and live progress bar streaming from `GET /api/jobs/{id}`—the run survives a page refresh. Then filter **Failed Predictions Only** and inspect the exact failed scene with evidence boxes alongside the model's reasoning vs ground truth.
5. **Research Insights:** Highlight observed category drops, occlusion sensitivity, and counterfactual minimal-pair deltas. Show that mock/demo runs are excluded from live findings.
6. **Shareable State:** Copy the URL (e.g. `#/eval_lab?run=eval_gemini_a1b2c3`) to prove every view and inspected run is deep-linkable.

## 3. Anticipated Technical Q&A
- **Q: How do you guarantee ground truth isn't circular or buggy?**
  - Ground truth is computed by `ground_truth/solvers.py`, while `validators/independent_validator.py` independently recomputes answers from raw coordinates, bounding boxes, and pixel ID masks, rejecting discrepancies, near-ties, and borderline occlusions.
- **Q: Why synthetic 2.5D images instead of scraped photos?**
  - Scraped images suffer from web-scale memorization, noisy human labels, and inability to isolate single variables. Synthetic scenes enable **counterfactual minimal pairs** (`base` vs `ppe_flipped` vs `occluded`) with identical layouts.
- **Q: How do you prevent models from failing due to JSON formatting rather than vision?**
  - `parse_model_output()` normalizes code fences, word numbers (`"three"` -> `3`), and label prefixes (`"Worker [A]"` -> `"A"`), separating format issues from genuine visual reasoning errors.
