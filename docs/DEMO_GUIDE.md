# SITEGUARD AI — Live Demo Guide

This is the operating guide for demonstrating SITEGUARD AI live or recording the
13-minute walkthrough in [`VIDEO_SCRIPT.md`](VIDEO_SCRIPT.md).

## What the demo proves

By the end, the viewer should believe five things:

1. The scenes are deterministic and procedurally generated, not scraped.
2. The ground truth is derived from geometry and pixel masks, not an LLM.
3. Every task is independently validated before it enters the benchmark.
4. Evaluations are blinded and durable, with inspectable per-task evidence.
5. The whole stack is deployable: Docker, same-origin proxy, persistent SQLite,
   security controls, and a public URL.

## 10-minute pre-flight

### 1. Start the stack

```powershell
docker compose up -d
docker compose ps
```

Both services should be `Up (healthy)`.

### 2. Verify the frontend proxy and data

```powershell
Invoke-RestMethod http://localhost:3000/api/health | ConvertTo-Json
Invoke-RestMethod http://localhost:3000/api/overview | ConvertTo-Json
```

Reference counts at the time of writing:

| Metric | Value |
| --- | --- |
| Datasets | 2 |
| Scenes | 78 |
| Valid tasks | 599 |
| Real evaluation runs | 7 |
| Mock runs | 0 |
| Predictions | 213 |

### 3. Pre-warm the live provider (recommended)

Do not discover an expired API key on camera. Queue one tiny evaluation first:

```powershell
$body = @{
  dataset_id = "siteguard_lab_v1"
  provider   = "gemini"
  model_name = "gemini-3.5-flash-lite"
  max_tasks  = 1
} | ConvertTo-Json

$job = Invoke-RestMethod http://localhost:3000/api/evaluations/run `
  -Method Post -ContentType "application/json" -Body $body

Invoke-RestMethod "http://localhost:3000/api/jobs/$($job.job_id)" | ConvertTo-Json -Depth 6
```

If this fails, use `mock_demo` for the recording and label it clearly, or fix the
key before recording.

### 4. Pre-build a small dataset (optional)

If you do not want to wait on camera, build a tiny dataset before recording:

```powershell
$body = @{
  dataset_id             = "demo_live_v1"
  name                   = "Demo Live Dataset"
  scenes_per_difficulty  = 1
  counterfactual_groups  = 0
  base_seed              = 4242
} | ConvertTo-Json

$job = Invoke-RestMethod http://localhost:3000/api/datasets/build `
  -Method Post -ContentType "application/json" -Body $body
```

Then record the registry result and describe the build step without waiting.

### 5. Prepare the fallback

Have a second browser tab already open on Model Eval Lab with:

- Dataset: `siteguard_lab_v1`
- Provider: `Demo Mode (Mock Baseline)`
- Tasks: `3`

If the live call fails, switch tabs and say: "For reproducibility, the demo
baseline is deterministic and tagged `is_mock=true`, so it never mixes with live
findings."

### 6. Public URL (optional but recommended for the ending)

```powershell
.\scripts\public-demo.ps1
```

The URL is printed and written to `data/public-url.txt`. Open it in a tab so the
final "this is live" shot is instant.

### 7. Recording setup

- Browser at 1920×1080, zoom 110–125%, bookmarks bar hidden.
- Close notifications, chat apps, and personal tabs.
- OBS at 1080p30 or 1080p60, cursor highlight on.
- Mic check and a 10-second test recording.
- Optional: a second display with this guide and the script.

## Demo path at a glance

| Stop | View | Time | Purpose |
| --- | --- | --- | --- |
| 1 | Overview | 1:30 | Show real telemetry and validation funnel |
| 2 | Scene Factory | 2:00 | Render a deterministic scene and inspect geometry |
| 3 | Dataset Factory | 1:00 | Show validated dataset output and ZIP export |
| 4 | Benchmark Explorer | 1:30 | Inspect tasks, evidence, and rejected tasks |
| 5 | Model Eval Lab | 2:15 | Run a blinded evaluation and inspect predictions |
| 6 | Model Comparison | 1:00 | Compare models and error taxonomy |
| 7 | Research Insights | 0:45 | Show counterfactuals, rejection audit, limitations |
| 8 | Settings + public URL | 0:45 | Prove production shape and deployment |

Total: about 10:45 of content, plus intro and close. The full script runs
13–14 minutes with natural pauses.

## Stop-by-stop clicks

### 1. Overview

- Click **Overview** in the sidebar.
- Point to the four KPI cards:
  - **GENERATED SCENES**
  - **VERIFIED BENCHMARK TASKS**
  - **EVALUATED FRONTIER MODELS**
  - **COMPLETED EXPERIMENTS**
- Hover the **Task Category Coverage** bars.
- Point to **Difficulty Stratification** and the **Validation Funnel**.
- Click a row in **Recent Evaluation Experiments** to open the trace modal.
- Optional: click **Inspect Predictions in Eval Lab** to jump to the run.

Talking point: the funnel is accepted vs rejected, not just a task count.

### 2. Scene Factory

- Click **Scene Factory**.
- Set:
  - **Random Seed**: `42`
  - **Difficulty**: `MEDIUM (Moderate occlusion)`
  - **Environment**: `Warehouse Floor`
  - **Lighting**: `Normal Industrial`
- Click **Render Preview Scene**.
- Toggle **Clean** / **Marked [A/B]**.
- Toggle **Object BBoxes**.
- Hover a row in **Ground-Truth Manifest** to highlight its box.
- Open **Inspect Raw Scene JSON (N objects)**.
- Point to **Objects**, **Relationships**, **Visual dHash**, **Min Object Vis**.

Talking point: the ID mask measures occlusion; the same geometry feeds the validator.

### 3. Dataset Factory

- Scroll to **Batch Dataset Factory**.
- Show **Dataset ID**, **Scenes / Difficulty**, **CF Triplets**.
- If recording live, use:
  - Dataset ID: `demo_live_v1`
  - Scenes / Difficulty: `1`
  - CF Triplets: `0`
- Click **Build Validated Dataset** and show the progress bar.
- If pre-built, point to **Generated Datasets Registry** instead.
- Show **Download ZIP** on a dataset row.

Talking point: the job is durable and continues if the page is refreshed.

### 4. Benchmark Explorer

- Click **Benchmark Explorer**.
- Click several category tabs: **Counting**, **Attributes**, **Spatial**, **Safety**,
  **Relationships**, **Scene**, **Occlusion**, **Multi-Step**.
- Filter **Difficulty** to `HARD`.
- Type a search term, then clear it.
- Click a task row to open the evidence inspector.
- Hover a bounding box.
- Change **Validation Status** to `Rejected (Quality Audit)`.
- Change it back to `Accepted Only`.

Talking point: rejected tasks are visible on purpose; a benchmark is defined by
what it refuses to ship.

### 5. Model Eval Lab

- Click **Model Eval Lab**.
- Set:
  - **Dataset**: `siteguard_lab_v1`
  - **Provider**: `Google Gemini (AI Studio)`
  - **Model ID**: `gemini-3.5-flash-lite`
  - **Category Filter**: `All Categories`
  - **Diff**: `All`
  - **Tasks**: `3`
- Click **Run Evaluation**.
- Show the progress bar, timer, and job message.
- Optional: refresh the page mid-run to prove reconnection.
- On completion, point to:
  - Accuracy banner
  - PASS / FAIL counts
  - Average latency
  - Cost
- Scroll to **Prediction & Evidence Inspector**.
- Use **All**, **Failed Only**, **Passed** filters.
- Open a prediction card and compare **REFERENCE** vs **MODEL PREDICTION**.
- Point to the evidence boxes and error category badge.
- Then select the earlier 24-task run `eval_gemini_b763ac` from the run selector.
  It has 8 failures at 66.7% accuracy.
- Click **Failed Only (8)** and open one failure. This is the strongest evidence
  that the benchmark measures real error modes, not just a happy path.

Talking point: blinded means the model never receives scene ID, category,
filename, or ground truth.

### 6. Model Comparison

- Click **Model Comparison**.
- Point to **Category-Wise Accuracy Profile**.
- Point to **Accuracy vs. Inference Latency**.
- Point to **Benchmark Leaderboard Matrix**.
- Click a model row.
- Show **Stress-Test Breakdown**: difficulty, occlusion, clutter.
- Show **Error Taxonomy Distribution**.

Talking point: a single accuracy number hides where the model fails.

### 7. Research Insights

- Click **Research Insights**.
- Show **Counterfactual Degradation Slope**.
- Show **Validation Rejection Audit**.
- Show **Observed Empirical Findings**.
- Show **Methodological Limitations**.
- Show **Exportable Markdown Report Preview**.

Talking point: counterfactual triplets isolate PPE and occlusion sensitivity.

### 8. Settings and public URL

- Click **System Settings**.
- Point to:
  - **Active API Base URL**
  - **Credential Policy**
  - **Runtime**
  - **Hardening & Workers**
  - **Multimodal Provider Configuration**
  - **Storage & Persistence Paths**
- Cut to a terminal:

```powershell
docker compose ps
Invoke-RestMethod http://localhost:3000/api/health | ConvertTo-Json
```

- Cut to the public URL tab and reload it.

Talking point: one public port serves dashboard, API, and images through the
Next.js proxy; credentials stay server-side.

## Optional terminal segment

Use this to prove the API contract and the async job model.

### Health

```powershell
Invoke-RestMethod http://localhost:3000/api/health | ConvertTo-Json
```

### Queue an evaluation (HTTP 202)

```powershell
$body = @{
  dataset_id = "siteguard_lab_v1"
  provider   = "gemini"
  model_name = "gemini-3.5-flash-lite"
  max_tasks  = 3
} | ConvertTo-Json

$queued = Invoke-RestMethod http://localhost:3000/api/evaluations/run `
  -Method Post -ContentType "application/json" -Body $body

$queued | ConvertTo-Json -Depth 5
"job_id=$($queued.job_id) status=$($queued.status)"
```

### Poll the durable job

```powershell
Invoke-RestMethod "http://localhost:3000/api/jobs/$($queued.job_id)" | ConvertTo-Json -Depth 6
```

### Security controls (optional, requires write protection enabled)

```powershell
# Missing key: expect 401
curl.exe -i -X POST http://localhost:3000/api/scenes/preview `
  -H "Content-Type: application/json" -d '{\"seed\":42}'

# Wrong key: expect 401
curl.exe -i -X POST http://localhost:3000/api/scenes/preview `
  -H "Content-Type: application/json" -H "X-API-Key: wrong" -d '{\"seed\":42}'
```

Rate limiting returns `429` with `Retry-After` after the configured window.

## Contingencies

| Problem | Recovery |
| --- | --- |
| No provider key | Switch to **Demo Mode (Mock Baseline)** and say it is isolated |
| Live call is slow | Use 3 tasks, voice over the wait, or cut to a pre-recorded completion |
| Tunnel is down | Record on `localhost:3000`; show the public URL at the end |
| Dataset build is slow | Pre-build before recording; show the registry and ZIP |
| Rejected tab is empty | Explain the validator and show accepted tasks instead |
| API offline | Start the stack; the UI shows a red banner and `Backend Offline` |
| Browser cache confusion | Hard refresh, or open the public URL in a fresh profile |

## Emergency reset

If the demo state gets messy:

```powershell
docker compose restart
Invoke-RestMethod http://localhost:3000/api/health | ConvertTo-Json
```

Do not delete `data/siteguard.db` during a demo. It contains the real lab history.
