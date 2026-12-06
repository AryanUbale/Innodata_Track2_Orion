import type {
  BenchmarkTask,
  DatasetSummary,
  EvalRunSummary,
  HumanTask,
  ImageInspection,
  InsightsData,
  Job,
  JobListResponse,
  OverviewData,
  PredictionRecord,
  QualityReport,
  RealLabels,
  RealLabelScore,
  RealValidationSummary,
  SettingsStatus,
} from "@/types/siteguard";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");
const API_KEY = process.env.NEXT_PUBLIC_API_KEY || "";

export function getApiBaseUrl(): string {
  if (API_BASE) return API_BASE;
  if (typeof window !== "undefined") return window.location.origin;
  return "http://127.0.0.1:8000";
}

export function assetUrl(path?: string): string {
  if (!path) return "";
  if (path.startsWith("http")) return path;
  return `${API_BASE}${path}`;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function formatDetail(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object") return fallback;
  const detail = (payload as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => {
      if (item && typeof item === "object") {
        const entry = item as { loc?: unknown[]; msg?: string };
        const location = Array.isArray(entry.loc) ? entry.loc.slice(1).join(".") : "";
        return location ? `${location}: ${entry.msg ?? "invalid value"}` : entry.msg ?? "invalid value";
      }
      return String(item);
    });
    return messages.join("; ") || fallback;
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit, timeoutMs = 45_000): Promise<T> {
  const controller = new AbortController();
  const externalSignal = init?.signal;
  const onExternalAbort = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) controller.abort();
    else externalSignal.addEventListener("abort", onExternalAbort);
  }
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        ...(API_KEY ? { "X-API-Key": API_KEY } : {}),
        ...(init?.headers || {}),
      },
      cache: "no-store",
      signal: controller.signal,
    });

    const text = await response.text();
    let payload: unknown = null;
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch {
        payload = null;
      }
    }

    if (!response.ok) {
      throw new ApiError(
        formatDetail(payload, text || `Request failed with HTTP ${response.status}`),
        response.status
      );
    }
    return payload as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("Request was cancelled or timed out.", 0);
    }
    throw new ApiError(
      `Cannot reach the FastAPI backend at ${API_BASE}. Start it with: uvicorn app.main:app --reload`,
      0
    );
  } finally {
    clearTimeout(timer);
    externalSignal?.removeEventListener("abort", onExternalAbort);
  }
}

function delay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Polling aborted", "AbortError"));
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    function onAbort() {
      clearTimeout(timer);
      reject(new DOMException("Polling aborted", "AbortError"));
    }
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

export interface WaitForJobOptions {
  onUpdate?: (job: Job) => void;
  intervalMs?: number;
  timeoutMs?: number;
  signal?: AbortSignal;
}

/** Poll a background job until it reaches a terminal state. */
export async function waitForJob(jobId: string, options: WaitForJobOptions = {}): Promise<Job> {
  const { onUpdate, intervalMs = 1000, timeoutMs = 15 * 60 * 1000, signal } = options;
  const startedAt = Date.now();

  for (;;) {
    if (signal?.aborted) throw new DOMException("Polling aborted", "AbortError");
    const job = await api.job(jobId);
    onUpdate?.(job);
    if (job.status === "completed" || job.status === "failed") return job;
    if (Date.now() - startedAt > timeoutMs) {
      throw new ApiError("The job is taking longer than expected. Refresh to reconnect.", 0);
    }
    await delay(intervalMs, signal);
  }
}

export const api = {
  health: () =>
    request<{ status: string; service: string; version?: string; database?: string }>("/api/health", undefined, 10_000),
  overview: () => request<OverviewData>("/api/overview"),
  datasets: () => request<DatasetSummary[]>("/api/datasets"),
  buildDataset: (payload: Record<string, unknown>) =>
    request<Job>("/api/datasets/build", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  previewScene: (payload: Record<string, unknown>) =>
    request<{ image_url: string; marked_image_url: string; scene: Record<string, unknown> }>(
      "/api/scenes/preview",
      { method: "POST", body: JSON.stringify(payload) },
      90_000
    ),
  sceneDetail: (sceneId: string) =>
    request<{ dataset_id: string; image_url: string; scene: Record<string, unknown> }>(
      `/api/scenes/${encodeURIComponent(sceneId)}`
    ),
  tasks: (params: URLSearchParams) =>
    request<{ total: number; limit?: number; offset?: number; items: BenchmarkTask[] }>(
      `/api/tasks?${params.toString()}`
    ),
  evaluations: (includeMock = true) =>
    request<EvalRunSummary[]>(`/api/evaluations?include_mock=${includeMock}`),
  runEvaluation: (payload: Record<string, unknown>) =>
    request<Job>("/api/evaluations/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  evaluationDetail: (runId: string) =>
    request<{ summary: EvalRunSummary; predictions: PredictionRecord[] }>(
      `/api/evaluations/${encodeURIComponent(runId)}`
    ),
  job: (jobId: string) => request<Job>(`/api/jobs/${encodeURIComponent(jobId)}`),
  jobs: (limit = 20) => request<JobListResponse>(`/api/jobs?limit=${limit}`),
  insights: (includeMock = false) =>
    request<InsightsData>(`/api/analytics/insights?include_mock=${includeMock}`),
  settings: () => request<SettingsStatus>("/api/settings/status"),
  inspectImage: async (payload: {
    image_base64: string;
    provider: string;
    model_name?: string;
    robustness_test?: boolean;
    occlusion_test?: boolean;
  }) => {
    try {
      // Returns a job handle; poll it with waitForJob and read the report from job.result.
      return await request<Job>("/api/inspect/image", { method: "POST", body: JSON.stringify(payload) }, 90_000);
    } catch (error) {
      // A bare 404 here means the backend predates this feature (frontend deployed, backend not).
      if (error instanceof ApiError && error.status === 404) {
        throw new ApiError(
          "The backend does not have the Image Inspector endpoint yet. Redeploy the backend " +
            "(e.g. the Railway service) from the latest main branch, then try again.",
          404
        );
      }
      if (error instanceof ApiError && (error.status === 413 || error.status === 502)) {
        throw new ApiError(
          "The upload was rejected before it reached the server, usually because the image is too large. " +
            "Try a smaller photo or a screenshot of it.",
          error.status
        );
      }
      throw error;
    }
  },
};

export const validationApi = {
  saveLabels: (inspectionId: string, labels: RealLabels) =>
    request<RealLabelScore>(`/api/validation/real/${encodeURIComponent(inspectionId)}/labels`, {
      method: "POST",
      body: JSON.stringify(labels),
    }),
  summary: () => request<RealValidationSummary>("/api/validation/real"),
  exportSet: () => request<unknown[]>("/api/validation/real/export"),
};

export const humanApi = {
  tasks: (datasetId: string, n: number) =>
    request<{ dataset_id: string; items: HumanTask[] }>(
      `/api/human/tasks?dataset_id=${encodeURIComponent(datasetId)}&n=${n}`
    ),
  submit: (payload: { dataset_id: string; annotator: string; answers: { task_id: string; answer: string }[] }) =>
    request<EvalRunSummary>("/api/human/runs", { method: "POST", body: JSON.stringify(payload) }, 120_000),
};

export type { QualityReport };
