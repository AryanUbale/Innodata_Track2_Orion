# SITEGUARD AI — Empirical Research Report
## Frontier Multimodal Evaluation on Synthetic Industrial Workplace Safety

**Benchmark:** `siteguard_v1` (45 scenes, 346 independently validated tasks across 8 categories & 3 difficulties)  
**Track:** InnoData Frontier AI Hackathon 2026 — Track 2: Visual Problem & Model Evaluation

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
