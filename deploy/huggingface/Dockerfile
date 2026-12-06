# SiteGuard AI backend image (used by Railway, and usable as a Hugging Face Docker Space).
# Built from the repository root (Railway), it uses the code in the build context, so every
# deploy ships the exact commit being deployed. Copied alone into a Hugging Face Space
# (with README.md), it has no backend/ in its context and clones REPO instead.
# Either way it rebuilds the siteguard_v2 dataset from its seed and loads the saved Gemini runs.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    SITEGUARD_ENVIRONMENT=production \
    SITEGUARD_DATA_DIR=/app/datasets \
    SITEGUARD_EXPERIMENTS_DIR=/app/experiments \
    SITEGUARD_DB_PATH=/app/data/siteguard.db

RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

ARG REPO=https://github.com/rayyanshk03/site-guard-ai.git
ARG REF=main
COPY . /src
RUN if [ ! -d /src/backend ]; then rm -rf /src && git clone --depth 1 --branch "${REF}" "${REPO}" /src; fi

WORKDIR /app
RUN pip install -r /src/backend/requirements.txt && cp -r /src/backend/. /app/ \
    && mkdir -p /app/datasets /app/experiments /app/data

RUN python cli.py build-dataset --dataset-id siteguard_v2 \
        --name "SiteGuard v2 (balanced, confusers)" \
        --scenes-per-difficulty 60 --counterfactual-groups 10 --base-seed 2026 > /dev/null \
    && python /src/deploy/huggingface/seed_demo_runs.py /src/deploy/huggingface/demo_runs

RUN useradd --create-home --uid 1000 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--workers", "1"]
