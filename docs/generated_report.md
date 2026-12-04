# SITEGUARD AI — Empirical Research Insights Report

## Experimental Setup
- Datasets analyzed: 1
- Evaluation runs analyzed: 3 (include_mock=False)

## Observed Findings
- gemini/gemini-3.5-flash-lite [cctv] achieved 68.7% overall accuracy across 150 verified tasks (95% bootstrap CI: [60.7%, 76.0%]).
- Strongest category for gemini/gemini-3.5-flash-lite [cctv]: attribute_recognition (85.7%); weakest category: occlusion_and_visibility (44.4%).
- Occlusion impact on gemini/gemini-3.5-flash-lite [cctv]: clear visibility accuracy was 65.9% vs 72.9% on partially occluded evidence.
- Complexity scaling on gemini/gemini-3.5-flash-lite [cctv]: EASY=76.0% vs HARD=58.0%.
- gemini/gemini-3.5-flash-lite [BLIND: no image] achieved 37.3% overall accuracy across 150 verified tasks (95% bootstrap CI: [29.3%, 46.0%]).
- Strongest category for gemini/gemini-3.5-flash-lite [BLIND: no image]: attribute_recognition (66.7%); weakest category: object_counting (5.6%).
- Occlusion impact on gemini/gemini-3.5-flash-lite [BLIND: no image]: clear visibility accuracy was 42.9% vs 28.8% on partially occluded evidence.
- Complexity scaling on gemini/gemini-3.5-flash-lite [BLIND: no image]: EASY=50.0% vs HARD=24.0%.
- gemini/gemini-3.5-flash-lite achieved 74.0% overall accuracy across 150 verified tasks (95% bootstrap CI: [66.0%, 81.3%]).
- Strongest category for gemini/gemini-3.5-flash-lite: object_counting (88.9%); weakest category: safety_violation_detection (50.0%).
- Occlusion impact on gemini/gemini-3.5-flash-lite: clear visibility accuracy was 71.4% vs 78.0% on partially occluded evidence.
- Complexity scaling on gemini/gemini-3.5-flash-lite: EASY=82.0% vs HARD=60.0%.
- gemini/gemini-3.5-flash-lite scored 74.0% vs 52.0% for always guessing the most common answer and 35.7% for random guessing on the same 150 tasks (lift over majority: +22.0 pts).
- Vision dependence for gemini/gemini-3.5-flash-lite: 74.0% with the image vs 37.3% blind (+36.7 pts attributable to seeing the image).
- Robustness of gemini/gemini-3.5-flash-lite to cctv: 74.0% clean vs 68.7% degraded (-5.3 pts).

## Model vs Non-Visual Baselines
Random = expected accuracy of a uniform guess. Majority = always answering the most common answer for that question family. Both are scored on the same tasks as the model.

| Run | Model | Input | Tasks | Accuracy | Random | Majority | Lift vs majority |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| `v2_flashlite_cctv` | gemini/gemini-3.5-flash-lite | image (cctv) | 150 | 68.7% | 35.7% | 52.0% | +16.7 pts |
| `v2_flashlite_blind` | gemini/gemini-3.5-flash-lite | blind (no image) | 150 | 37.3% | 35.7% | 52.0% | -14.7 pts |
| `v2_flashlite` | gemini/gemini-3.5-flash-lite | image | 150 | 74.0% | 35.7% | 52.0% | +22.0 pts |

## Camera-Realism Robustness
Same tasks, same model; only image quality changes. Reference answers are unchanged.

| Model | Degradation | Clean | Degraded | Change |
| --- | --- | ---: | ---: | ---: |
| gemini/gemini-3.5-flash-lite | cctv | 74.0% | 68.7% | -5.3 pts |

## Difficulty Curves (clean-image runs)
Accuracy (n) in each bin of a controlled scene variable.

**Visibility of the least-visible evidence object**

| Model | <40% | 40-60% | 60-80% | 80-95% | >=95% |
| --- | ---: | ---: | ---: | ---: | ---: |
| gemini/gemini-3.5-flash-lite | – (0) | 42% (12) | 88% (41) | 86% (7) | 71% (90) |

**Objects in the scene**

| Model | <=11 | 12-16 | 17-19 | 20-22 | 23+ |
| --- | ---: | ---: | ---: | ---: | ---: |
| gemini/gemini-3.5-flash-lite | 83% (41) | 85% (27) | 75% (32) | 67% (9) | 59% (41) |

**PPE questions with vs without look-alike items (cloth cap, hi-vis-coloured shirt)**

| Model | no look-alike | look-alike PPE present |
| --- | ---: | ---: |
| gemini/gemini-3.5-flash-lite | 73% (49) | 36% (11) |

## Limitations
- Scenes are procedurally rendered 2.5D synthetic industrial environments rather than raw CCTV photographs; domain transfer to real-world camera noise and motion blur requires separate validation.
- Visual markers ([A], [B], ...) are used on individual-object tasks to provide unambiguous referents without leaking object IDs.