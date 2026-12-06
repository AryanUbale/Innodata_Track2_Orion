# SITEGUARD AI — Demo Video Script (about 5 minutes)

**Title:** Testing What AI Actually Sees
**Track:** InnoData AI Hackathon 2026 · Track 2: Visual Problem & Model Evaluation
**Site:** https://track2temp.vercel.app
**Format:** Screen recording with voiceover, 1080p, browser at 100% zoom
**Tone:** Calm and confident. Pause on each number so judges can read it.

The numbers below are what the live site showed on 6 Dec 2026. If you run new
evaluations, read whatever is on screen instead.

---

## Before you record (checklist)

1. **Deploy the latest main.** It includes the fix for "model reply was not valid JSON".
2. **Redo the Human Baseline.** Every Railway redeploy wipes the database, so your
   earlier human run is gone. Do it right before recording; 16 questions is enough.
3. **Label 2–3 real photos** in Image Inspector → "Enter the True Answers", so the
   Real-World Validation page has data. These are also wiped on redeploy.
4. **Warm up:** run one inspection with **gemini-3.5-flash-lite** before you hit
   record. The first call after a deploy is slower.
5. Always use **gemini-3.5-flash-lite** on camera. The full Flash model takes minutes.
6. Close other tabs and turn off notifications. Collapse nothing; the sidebar tells the story.

---

## 0:00–0:25 — Hook

**On screen:** Overview page, full frame.

**Say:**

> A vision model can look at a warehouse photo and describe it confidently, and
> still miss a worker with no hard hat, or call a knit cap a helmet.
> The question isn't "can it describe the scene". It's "what does it actually see?"
> This is SiteGuard AI: a benchmark that measures exactly that.

---

## 0:25–1:05 — The benchmark, in numbers

**On screen:** Stay on Overview. Hover each KPI card as you say it, then the
category chart and the validation funnel.

**Say:**

> We generate synthetic industrial scenes procedurally, so we know every pixel.
> Two hundred and ten scenes, one thousand eight hundred ninety candidate questions.
>
> Every answer is proven by an independent checker that reads the scene's ground truth,
> never by the model being tested. Questions that can't be answered without doubt
> are thrown out. Four hundred twenty-nine were rejected, leaving
> **1,461 verified questions** across eight categories: counting, PPE attributes,
> spatial reasoning, safety violations, relationships, scene understanding,
> occlusion, and multi-step reasoning, split across easy, medium and hard.

---

## 1:05–1:35 — How the scenes are made

**On screen:** Scene Factory. Pick **HARD**, **Loading Dock**, **Dim Overhead
Pools**, click **Render Preview Scene**. Point at the manifest and visibility ratios.

**Say:**

> Here's one scene being built. Difficulty, environment and lighting are all controlled.
> The manifest on the right is the ground truth: every worker, forklift, and pallet,
> with exactly how much of each one is visible. That's how we can ask
> "is this worker's helmet visible?" and know the true answer.

---

## 1:35–2:00 — Why we trust the questions

**On screen:** Benchmark Explorer. Filter to **Occlusion**, then switch the
status filter to **Rejected (Quality Audit)** and open one rejected task.

**Say:**

> Every question links to its evidence boxes. And here's what we rejected:
> workers standing right on a zone boundary, near-ties in distance, answers that
> were too predictable. If a human could argue about it, it's not in the benchmark.

---

## 2:00–2:55 — The results

**On screen:** Model Comparison. Show the leaderboard, then the stress-test
breakdown and error taxonomy. Then open Research Insights and scroll to the findings.

**Say:**

> We ran Gemini 3.5 Flash-Lite on 150 stratified tasks through the live API.
>
> It scored **74%**, with a 95% confidence interval of 66 to 81.
> Is that good? We check against baselines on the same questions:
> always guessing the most common answer gets 52%, random guessing gets 36%.
>
> Then the key experiment: we asked the same questions **without the image**.
> The model still scored 37%, just from priors. So **36.7 points** of its
> score comes from actually looking. That's the number that matters.
>
> We also degraded every image like a cheap CCTV camera. Accuracy dropped to
> 68.7%, five points lost to camera quality alone.
>
> And it fails where safety matters most: safety-violation questions were its
> weakest category at 50%. Easy scenes, 82%; hard scenes, 60%.
> The most common errors are spatial reasoning and multi-step reasoning.

---

## 2:55–3:55 — Now on a real photo (live)

**On screen:** Image Inspector. Click the sample **PPE look-alikes**. Provider
**Google Gemini**, model **gemini-3.5-flash-lite**. Tick both **CCTV robustness
test** and **Occlusion honesty test**. Click **Run Safety Inspection**.

**Say while it runs (about 20 seconds):**

> A benchmark is only useful if it transfers. So the Image Inspector runs the
> same eight checks on any photo you upload. This scene is built to trick models:
> knit caps that look like hard hats, yellow shirts that look like vests.

**When results appear:** hover a worker row so the box highlights. Point at the
Verdict, then the Violations.

> Every worker gets a box, and green, pink or orange tells you PPE is OK,
> missing, or can't be judged. Here's the verdict and each violation it found,
> with the evidence.

**Scroll to the CCTV card.**

> Same photo through a degraded camera. These are the answers that changed.
> If your safety system flips its answer because the camera is cheaper,
> you need to know that before you deploy it.

**Scroll to the Occlusion card.**

> And this is the honesty test. We cover the heads of workers the model was
> confident about, and ask again. The right answer is "cannot be determined".
> Every time it still claims a helmet, it's guessing, and a guessing safety
> system is worse than none.

**Click Export PDF report** (show the report briefly, then close it).

> One click gives a site manager a report they can file.

---

## 3:55–4:25 — Sim-to-real and humans

**On screen:** Real-World Validation page (real vs synthetic bars), then
Human Baseline (your result card, or Model Comparison with the human row).

**Say:**

> Two more honesty checks. Real-World Validation: we label real photos and
> compare the model's real accuracy with its synthetic accuracy, per category.
> A small gap means our synthetic benchmark predicts the real world.
>
> And Human Baseline: people answer the exact same blinded questions and are
> scored by the same scorer. So you can see where models are behind humans,
> not just behind each other.

---

## 4:25–4:55 — Close

**On screen:** Back to Overview. Slow scroll down to the run table.

**Say:**

> SiteGuard AI generates scenes with perfect ground truth, rejects every
> ambiguous question, and measures what models really see: with the image,
> without it, through a bad camera, and when the evidence is hidden.
> It's open, reproducible, and runs a full 150-question evaluation for about
> two cents.
>
> Testing what AI actually sees. Thank you.

---

## If something breaks on camera

- **Inspection shows an error:** click **Retry**. If it fails again, switch to the
  **Forklift lane** sample.
- **It takes longer than 40 seconds:** keep talking about the CCTV and occlusion
  tests; they run after the main check.
- **A page shows no data after a redeploy:** that's the ephemeral database.
  Skip that section and say "we ran this earlier", or re-record after redoing the checklist.

## Key numbers (one place)

| What | Value |
| --- | --- |
| Candidate questions → verified | 1,890 → 1,461 (77.3%), 429 rejected |
| Scenes | 210, 8 categories, easy / medium / hard |
| Gemini 3.5 Flash-Lite, with image | 74.0% (95% CI 66–81%) |
| Same model, no image (blind) | 37.3% → +36.7 pts from vision |
| Majority-answer / random baseline | 52.0% / 35.7% |
| CCTV-degraded images | 68.7% (−5.3 pts) |
| Easy vs hard | 82% vs 60% |
| Weakest category | Safety violations, 50% |
| Cost of a 150-question run | about $0.02 |
