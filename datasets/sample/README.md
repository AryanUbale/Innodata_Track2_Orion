# SiteGuard sample (60 tasks)

A small stratified sample of accepted, validated, answer-balanced tasks from `siteguard_sample_src`,
committed so the benchmark can be inspected without running the generator.
Regenerate with `python cli.py export-sample --dataset-id siteguard_sample_src --n 60 --seed 11`.

Each line of `tasks.jsonl` is one task: `question`, `answer_type`, `choices`, `reference_answer`,
`evidence_bboxes` (pixel boxes of the objects the answer depends on), and the `validation` record
from the independent validator. `image_filename` points into `images/`; `*_marked.png` images carry
the `[A]`, `[B]` worker labels that questions refer to.

| Category | Tasks |
| --- | ---: |
| `attribute_recognition` | 8 |
| `multi_step_reasoning` | 8 |
| `object_counting` | 8 |
| `object_relationships` | 8 |
| `occlusion_and_visibility` | 7 |
| `safety_violation_detection` | 7 |
| `scene_understanding` | 7 |
| `spatial_reasoning` | 7 |
