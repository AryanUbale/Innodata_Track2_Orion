# SITEGUARD AI — Empirical Research Report
## Frontier Multimodal Evaluation on Synthetic Industrial Workplace Safety

**Benchmark:** `siteguard_v1` (45 scenes, 346 independently validated tasks across 8 categories & 3 difficulties)  
**Track:** InnoData Frontier AI Hackathon 2026 — Track 2: Visual Problem & Model Evaluation

> **Dataset version note.** The results below were measured on an early 45-scene / 346-task build of `siteguard_v1`. The manifest committed at `datasets/manifests/siteguard_v1.json` (207 scenes, 1,626 accepted tasks) comes from a later, larger rebuild under the same ID, and these runs have not been repeated on it. That build also predates answer balancing (Section 7), so read every accuracy here against the majority-answer baseline, which was about 50% on unbalanced builds.

---

## 1. Benchmark Dataset & Independent Quality Audit (`siteguard_v1`)

- **Total Scenes Generated:** 45 (30 stratified across `easy`/`medium`/`hard` + 15 counterfactual scenes across 5 controlled triplet groups: `base`, `ppe_flipped`, `occluded`)
- **Total Candidate Tasks Generated:** 405
- **Accepted Tasks:** **346 (85.43%)**
- **Rejected Tasks:** **59 (14.57%)** — automatically filtered by `validators/independent_validator.py`

### Automated Rejection Breakdown
| Rejection Reason | Count | Why Rejected |
| :--- | :---: | :--- |
| `near_tie_spatial_distance` | 19 | Top-2 worker-to-forklift distances within `< 4.5%` margin |
| `worker_on_zone_boundary` | 14 | Worker standing within `1.5%` of forklift lane edge |
| `ambiguous_horizontal_alignment` | 11 | Left/Right separation `< 7%` of image width |
| `equidistant_equipment_ambiguity` | 9 | Worker nearly equidistant to two different equipment classes |
| `boundary_distance_near_equipment` | 3 | Distance right on `22%` proximity threshold |
| `occluded_torso_in_multistep_reasoning` | 3 | Torso pixel visibility `< 40%` for vest check |
| `occluded_head_in_multistep_reasoning` | 3 | Head pixel visibility `< 40%` for helmet check |

*(Note: A single rejected task may trigger multiple checks.)*

### Accepted Task Distribution
- **By Category:** `spatial_reasoning` (60), `object_counting` (45), `attribute_recognition` (45), `safety_violation_detection` (45), `scene_understanding` (45), `occlusion_and_visibility` (45), `object_relationships` (33), `multi_step_reasoning` (28)
- **By Difficulty:** `easy` (80), `medium` (147), `hard` (119)

---

## 2. Experimental Setup

All evaluations were run **blinded** (`temperature = 0.0`) using standardized JSON-structured visual prompts (`build_blinded_prompt`). Models received only the rendered PNG image and question text—never scene JSON, bounding boxes, difficulty labels, or ground truth.

| Run ID | Model | Tasks Requested | Validly Evaluated | Failed API Calls | Overall Accuracy | 95% Bootstrap CI | Binary F1 | Avg Latency | Cost (USD) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `eval_gemini_4724bb` | `gemini/gemini-3.5-flash-lite` | 72 | 66 | 6 | **72.7%** | [62.1%, 83.3%] | 0.864 | 1,755.9 ms | \$0.0095 |
| `eval_gemini_35_flash_lite` | `gemini/gemini-3.5-flash-lite` | 72 | 65 | 7 | **73.9%** | [63.1%, 84.6%] | 0.850 | 1,265.1 ms | \$0.0092 |
| `eval_gemini_35_flash` | `gemini/gemini-3.5-flash` | 16 | 16 | 0 | **87.5%** | [68.8%, 100.0%] | 1.000 | 75,592.7 ms | \$0.0034 |

*(Note: API failures in `gemini-3.5-flash-lite` were caused by transient Google AI Studio Free Tier `429` RPM / `503` service errors and were excluded from accuracy denominators rather than scored as reasoning errors. `eval_gemini_35_flash` evaluated a smaller stratified sample of 16 tasks due to Free Tier latency/rate limits.)*

---

## 3. Category-Wise Performance Comparison

| Visual Task Category | `gemini-3.5-flash-lite` (`eval_gemini_35_flash_lite`) | `gemini-3.5-flash-lite` (`eval_gemini_4724bb`) | `gemini-3.5-flash` (`eval_gemini_35_flash`) |
| :--- | :---: | :---: | :---: |
| `attribute_recognition` | **100.0%** | **100.0%** | **100.0%** |
| `scene_understanding` | **100.0%** | **100.0%** | **100.0%** |
| `occlusion_and_visibility` | **100.0%** | **100.0%** | **100.0%** |
| `object_counting` | 87.5% | 75.0% | **100.0%** |
| `spatial_reasoning` | 88.9% | **100.0%** | — *(not sampled in 16-task cap)* |
| `object_relationships` | **75.0%** | 62.5% | 66.7% |
| `safety_violation_detection` | 25.0% | 25.0% | **100.0%** |
| `multi_step_reasoning` | 22.2% | 12.5% | **66.7%** |

---

## 4. Complexity, Occlusion & Counterfactual Sensitivity

### A. Performance Under Occlusion (`eval_gemini_35_flash_lite`)
- **Clear evidence (`whole >= 0.85`):** **79.0%** (`eval_gemini_4724bb`: **80.0%**)
- **Partially occluded evidence (`whole < 0.85`):** **66.7%** (`eval_gemini_4724bb`: **64.5%**)
- **Observed drop:** **-12.3 to -15.5 percentage points** under partial occlusion.

### B. Performance by Scene Object Count (`eval_gemini_35_flash_lite`)
- **Low clutter (`<= 10` objects):** **93.3%** (`eval_gemini_4724bb`: **92.3%**)
- **Medium clutter (`11–14` objects):** **87.5%** (`eval_gemini_4724bb`: **88.9%**)
- **High clutter (`15+` objects):** **64.3%** (`eval_gemini_4724bb`: **63.6%**)

### C. Counterfactual Minimal-Pair Sensitivity (`eval_gemini_35_flash_lite`, 45 counterfactual tasks)
Using identical layouts from the same seed (`base`, `ppe_flipped`, `occluded`):
- **`base`:** **62.5%** (16 tasks)
- **`ppe_flipped`:** **64.3%** (14 tasks) — confirms the model responds to visual PPE state flips rather than static scene priors.
- **`occluded`:** **53.3%** (15 tasks) — **-9.2 percentage point degradation** caused solely by placing a foreground cargo stack partially in front of the target worker.

---

## 5. Observed Failure Patterns (Qualitative Error Analysis)

1. **Clearance-Zone & Low-Profile Obstruction Blindness (`safety_violation_detection`):**
   - `gemini-3.5-flash-lite` scored **25.0%** across both runs (6 failures each).
   - Inspecting failed predictions (e.g., `siteguard_v1_easy_001__safety_exit_blocked`) shows an empty wooden pallet positioned inside the green `exit_clearance` zone in front of the emergency exit door. However, `gemini-3.5-flash-lite` repeatedly responded `"No"` with reasoning such as *"The green emergency exit door and sign... are clear and unobstructed."* It checked the door surface itself rather than the floor clearance perimeter. By contrast, `gemini-3.5-flash` scored **100.0%** on sampled safety violation tasks.
2. **Compositional Binding Collapse (`multi_step_reasoning`):**
   - Requiring simultaneous evaluation of **floor zone membership** (`inside yellow forklift lane`) and **PPE status** (`missing helmet` or `wearing vest`) dropped `gemini-3.5-flash-lite` to **12.5%–22.2%** (7 failures per run) and remained the single hardest category for `gemini-3.5-flash` (**66.7%**).
   - Models frequently miscounted by 1–2 workers when workers stood near lane edges or misbound a helmet from an adjacent worker onto a target worker.
3. **2.5D Depth Projection Confusion (`object_relationships`):**
   - On `gemini-3.5-flash`, one of its only two errors occurred when worker `[A]` was vertically above a foreground storage rack in 2D image coordinates (`"positioned directly above the lower storage rack"`), causing the model to pick `Storage Rack` instead of the `Forklift` actually adjacent on the floor plane.
4. **Strong Abstention & Single-Attribute Perception:**
   - Both models achieved **100.0%** on `attribute_recognition`, `scene_understanding`, and `occlusion_and_visibility` (correctly selecting `"Cannot be determined"` when a worker's hands were occluded behind cargo).

---

## 6. Conclusions, Limitations & Future Work

- **Observed Conclusions:** Lightweight multimodal models (`gemini-3.5-flash-lite`) match larger flash tiers on isolated attribute checks (`100%`) and abstention calibration (`100%`), yet suffer severe accuracy drops on **multi-step compositional reasoning (`12.5%–22.2%`)**, **floor-clearance safety violations (`25.0%`)**, **high object clutter (`-29%` from <=10 to 15+ objects)**, and **counterfactual occlusion (`-9.2%`)**.
- **Test-Retest Reproducibility:** Running `gemini-3.5-flash-lite` twice on the same stratified slice yielded consistent overall accuracy (**72.7% vs. 73.9%**) and identical category rankings.
- **Limitations:**
  1. Synthetic 2.5D scenes enable exact occlusion masks and counterfactual twins, but differ visually from real factory CCTV footage (lens distortion, motion blur, clothing wrinkles).
  2. `gemini-3.5-flash` was evaluated on 16 stratified tasks (0 failed calls) due to Free Tier rate limits; scaling all models to the full 346-task suite and adding OpenAI/Anthropic baselines is straightforward once paid-tier rate limits are used.
  3. The runs above report no non-visual baselines. Unbalanced builds can be answered ~50% correctly by always giving the most common answer per question, e.g. "Is the emergency exit obstructed?" was "Yes" 81–84% of the time. Gemini's 25% on `safety_violation_detection` is consistent with a model that defaults to "No" on a "Yes"-heavy question, and the 100% categories may partly reflect answer priors.

---

## 7. Methodology Upgrades & Next Experiments

These additions make the results harder to dismiss. The numbers in this section come from a 40-scenes-per-difficulty test build and will be replaced by full runs.

**Answer balancing.** After validation, the most common answers within each question family are downsampled so no answer exceeds 55% (binary), 48% (3-way) or 40% (4-way). Dropped tasks are logged as `answer_prior_balancing`, and counterfactual triplets are never touched. On a 40-scenes-per-difficulty test build (with visual confusers), the majority-answer baseline fell from **50.5% to 44.5%** (random guessing: 36.6%), and 88% of tasks were kept. Integer-count questions stay above random because small counts are naturally more common.

**Visual confusers.** Medium/hard scenes include look-alike PPE: yellow knit caps (no brim) on workers without helmets, and hi-vis-coloured plain shirts (no reflective stripes) on workers without vests. They also add occluders that hide hands and cargo that blocks the extinguisher. On the test build, 98 of 288 PPE-type tasks have a look-alike among their evidence, "Cannot be determined" occlusion answers rose from 5 to 17, and the extinguisher question is now about 50/50.

**Camera-realism stress test.** The same tasks are re-run on blurred, compressed, noisy, dark, low-resolution or combined "CCTV" copies of each image (`--perturb`), so robustness to deployment conditions is measured directly.

**Non-visual baselines.** Every run is reported next to random-guess, majority-answer and **blind** (same model, no image) accuracy on the same tasks. `image − blind` is the share of the score that comes from actually seeing the image.

**Human validation.** Annotators answer a blind, stratified sample in a self-contained HTML sheet. We report each annotator's accuracy against the reference, pairwise Cohen's κ, majority-vote human accuracy, and tasks where humans agree with each other but not the reference (candidate label errors).

Commands to produce the final tables:

```bash
python cli.py build-dataset --dataset-id siteguard_v2 --scenes-per-difficulty 60 --counterfactual-groups 10
python cli.py baselines --dataset-id siteguard_v2
python cli.py evaluate --dataset-id siteguard_v2 --provider gemini    --max-tasks 400
python cli.py evaluate --dataset-id siteguard_v2 --provider gemini    --max-tasks 400 --blind
python cli.py evaluate --dataset-id siteguard_v2 --provider anthropic --max-tasks 400   # default claude-opus-5-5
python cli.py evaluate --dataset-id siteguard_v2 --provider anthropic --max-tasks 400 --blind
python cli.py evaluate --dataset-id siteguard_v2 --provider openai    --model <current-model> --max-tasks 400
python cli.py evaluate --dataset-id siteguard_v2 --provider gemini    --max-tasks 400 --perturb cctv
python cli.py evaluate --dataset-id siteguard_v2 --provider anthropic --max-tasks 400 --perturb cctv
python cli.py human-export --dataset-id siteguard_v2 --n 100
python cli.py human-score  --dataset-id siteguard_v2 answers_*.csv
python cli.py report --dataset-id siteguard_v2 --out-file ../docs/generated_report.md
```
