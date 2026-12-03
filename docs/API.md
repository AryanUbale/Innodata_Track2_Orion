# SITEGUARD AI — API Reference

Base URL (local): `http://127.0.0.1:8000`

Interactive schema: [`/docs`](http://127.0.0.1:8000/docs) · OpenAPI JSON: [`/openapi.json`](http://127.0.0.1:8000/openapi.json)

All responses are JSON unless noted. Expensive operations are **asynchronous**: they return `HTTP 202` with a job handle that is polled via `/api/jobs/{job_id}`.

---

## Authentication & Limits

| Control | Behaviour |
| --- | --- |
| Write protection | Optional. When `SITEGUARD_API_KEY` is set, every `POST` endpoint requires `X-API-Key: <key>`. `GET` endpoints stay open. |
| Rate limiting | Sliding-window throttle per client IP + path (`RATE_LIMIT_PER_MINUTE`, default `30`). Returns `429` with `Retry-After`. |
| Identifier safety | Dataset, scene, run, and job IDs must match `^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`. Invalid IDs return `400`; Pydantic-validated bodies return `422`. |
| Request tracing | Every response carries `X-Request-ID` and `X-Process-Time-Ms`. Clients may send their own `X-Request-ID`. |

```bash
curl -H "X-API-Key: $SITEGUARD_API_KEY" \
     -H "Content-Type: application/json" \
     -d '{"dataset_id":"siteguard_v1"}' \
     http://127.0.0.1:8000/api/evaluations/run
```

---

## Jobs

Every queued operation returns a **Job** object.

```json
{
  "job_id": "job_9f2c1a7b4d3e",
  "kind": "evaluation",
  "status": "running",
  "progress": 0.42,
  "message": "Evaluated 17/40 tasks (gemini-3.5-flash-lite)",
  "dataset_id": "siteguard_v1",
  "run_id": "eval_gemini_a1b2c3",
  "params": { "provider": "gemini", "max_tasks": 40 },
  "result": null,
  "error": null,
  "created_at": "2026-12-03T09:12:44.120+00:00",
  "started_at": "2026-12-03T09:12:44.320+00:00",
  "finished_at": null
}
```

- `status`: `queued` → `running` → `completed` | `failed`
- `progress`: `0.0`–`1.0`
- `result`: populated on success; shape depends on `kind` (see below)
- `error`: human-readable failure reason when `status == "failed"`
- `kind`: `dataset_build` | `evaluation`

Completed results:

```jsonc
// kind = dataset_build
{ "dataset_id": "siteguard_v1", "dataset_dir": "...", "quality_report": { /* TaskQualityReport */ } }

// kind = evaluation
{ "run_id": "eval_gemini_a1b2c3", "summary": { /* EvalRunSummary */ } }
```

### `GET /api/jobs`

Recent jobs, newest first.

| Query | Type | Default | Notes |
| --- | --- | --- | --- |
| `limit` | int | `20` | 1–100 |
| `status` | str | — | Filter by status |

```json
{ "items": [ /* Job */ ], "active": 2 }
```

### `GET /api/jobs/{job_id}`

Single job. Returns `404` if unknown.

> Jobs are persisted in SQLite, so polling survives page refreshes and API restarts. Jobs left `running` when the server stops are marked `failed` on startup.

---

## Datasets

### `GET /api/datasets`

Registry of generated datasets with embedded quality reports.

```json
[
  {
    "dataset_id": "siteguard_v1",
    "name": "SiteGuard Industrial Benchmark v1",
    "base_seed": 2026,
    "total_scenes": 36,
    "accepted_tasks": 412,
    "rejected_tasks": 18,
    "acceptance_rate": 0.958,
    "quality_report": { "...": "..." },
    "created_at": "2026-12-01T18:20:11+00:00"
  }
]
```

### `POST /api/datasets/build` → `202`

Queue procedural scene synthesis, eight-category task derivation, and independent validation.

```json
{
  "dataset_id": "siteguard_v2",
  "name": "Warehouse Safety Benchmark",
  "scenes_per_difficulty": 6,
  "counterfactual_groups": 3,
  "base_seed": 2026,
  "environment": null
}
```

| Field | Constraints |
| --- | --- |
| `dataset_id` | optional; auto-generated `siteguard_<hex>`; `^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$` |
| `name` | 1–160 chars |
| `scenes_per_difficulty` | 1–50 |
| `counterfactual_groups` | 0–20 |
| `base_seed` | 0 – 2 147 483 647 |
| `environment` | `warehouse` \| `construction` \| `logistics_yard` \| `null` |

Returns a `dataset_build` **Job**.

### `GET /api/datasets/{dataset_id}/export`

Downloads a portable ZIP bundle (`tasks.jsonl`, manifest, images, quality report). Returns `404` if the dataset has no directory on disk.

---

## Scenes & Tasks

### `POST /api/scenes/preview`

Render one deterministic scene with annotated evidence boxes.

```json
{ "seed": 42, "difficulty": "medium", "environment": "warehouse", "lighting": "normal" }
```

```json
{
  "image_url": "/static/datasets/generated/_preview/...png",
  "marked_image_url": "/static/datasets/generated/_preview/..._marked.png",
  "scene": { /* SceneRepresentation */ }
}
```

Image URLs are relative to the API host; prefix with the API base URL.

### `GET /api/scenes/{scene_id}`

Structured scene graph plus clean image URL.

### `GET /api/tasks`

SQL-paginated task browser.

| Query | Default | Notes |
| --- | --- | --- |
| `dataset_id` | — | Validated identifier |
| `category` | — | One of the eight task categories |
| `difficulty` | — | `easy` \| `medium` \| `hard` |
| `validation_status` | `accepted` | `accepted` \| `rejected` \| `all` |
| `search` | — | Case-insensitive substring on question text |
| `limit` | `60` | 1–300 |
| `offset` | `0` | ≥ 0 |

```json
{ "total": 412, "limit": 60, "offset": 0, "items": [ /* BenchmarkTask + dataset_id + image_url */ ] }
```

---

## Evaluations

### `POST /api/evaluations/run` → `202`

Queue a **blinded** evaluation. Models receive only the image and a standardized JSON prompt; scene IDs, filenames, categories, and ground truth are never sent to the provider.

```json
{
  "dataset_id": "siteguard_v1",
  "provider": "gemini",
  "model_name": "gemini-3.5-flash-lite",
  "max_tasks": 40,
  "categories": ["object_counting", "safety_violation_detection"],
  "difficulties": ["hard"]
}
```

| Field | Constraints |
| --- | --- |
| `dataset_id` | required, validated identifier |
| `provider` | `gemini` \| `openai` \| `anthropic` \| `mock_demo` |
| `model_name` | optional override, ≤128 chars |
| `max_tasks` | 1–500 (default `24`) |
| `categories` / `difficulties` | optional allow-lists |

Returns an `evaluation` **Job**. Use `mock_demo` for a deterministic, clearly labelled demonstration without credentials.

### `GET /api/evaluations`

Completed run summaries, newest first. Query `include_mock=false` to exclude demonstration runs.

### `GET /api/evaluations/{run_id}`

Full run detail for the inspector.

```json
{ "summary": { /* EvalRunSummary */ }, "predictions": [ /* per-task prediction + image_url + evidence_bboxes */ ] }
```

---

## Analytics & Status

### `GET /api/overview`

Dashboard aggregates: dataset/scene/task counts, real vs mock experiment counts, category and difficulty distributions, recent experiment summaries.

### `GET /api/analytics/insights`

Evidence-grounded research findings generated only from persisted runs.

| Query | Default |
| --- | --- |
| `dataset_id` | — |
| `include_mock` | `false` |

### `GET /api/settings/status`

Redacted runtime status. API keys are never returned—only `configured` booleans.

```json
{
  "version": "1.0.0",
  "environment": "production",
  "providers": {
    "gemini": { "configured": true, "default_model": "gemini-3.5-flash-lite", "env_var": "GEMINI_API_KEY" },
    "mock_demo": { "configured": true, "default_model": "demo-baseline-v1" }
  },
  "security": { "write_protection_enabled": true, "rate_limit_per_minute": 30 },
  "jobs": { "max_concurrent_jobs": 2 },
  "storage": { "data_dir": "...", "experiments_dir": "...", "db_path": "..." }
}
```

### `GET /api/health`

Liveness/readiness probe used by Docker and load balancers.

```json
{
  "status": "ok",
  "service": "SITEGUARD AI",
  "version": "1.0.0",
  "environment": "production",
  "database": "ok",
  "active_jobs": 0,
  "uptime_seconds": 812.4
}
```

`status` becomes `degraded` if the database probe fails; the endpoint still returns `200` so the container is not restarted on transient DB contention. Use `database == "ok"` for readiness gating.

---

## Error Format

FastAPI validation errors (`422`):

```json
{
  "detail": [
    { "loc": ["body", "dataset_id"], "msg": "String should match pattern ...", "type": "string_pattern_mismatch" }
  ]
}
```

Application errors (`400`, `401`, `404`, `429`, `500`) use a flat `detail` string:

```json
{ "detail": "Dataset 'missing' not found" }
```

---

## Polling Example

```bash
JOB=$(curl -s -X POST http://127.0.0.1:8000/api/evaluations/run \
  -H "Content-Type: application/json" \
  -d '{"dataset_id":"siteguard_v1","provider":"mock_demo","max_tasks":10}' | jq -r .job_id)

while true; do
  BODY=$(curl -s http://127.0.0.1:8000/api/jobs/$JOB)
  STATUS=$(echo "$BODY" | jq -r .status)
  echo "$STATUS $(echo "$BODY" | jq -r .progress)"
  [ "$STATUS" = "completed" ] && echo "$BODY" | jq .result && break
  [ "$STATUS" = "failed" ] && echo "$BODY" | jq .error && exit 1
  sleep 1
done
```
