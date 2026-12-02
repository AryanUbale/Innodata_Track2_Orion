const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export function getApiBaseUrl(): string {
  return API_BASE;
}

export function assetUrl(path?: string): string {
  if (!path) return "";
  if (path.startsWith("http")) return path;
  return `${API_BASE}${path}`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(body || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string; service: string }>("/api/health"),
  overview: () => request<import("@/types/siteguard").OverviewData>("/api/overview"),
  datasets: () => request<import("@/types/siteguard").DatasetSummary[]>("/api/datasets"),
  buildDataset: (payload: Record<string, unknown>) =>
    request<{ dataset_id: string; dataset_dir: string; quality_report: import("@/types/siteguard").QualityReport }>(
      "/api/datasets/build",
      { method: "POST", body: JSON.stringify(payload) }
    ),
  previewScene: (payload: Record<string, unknown>) =>
    request<{ image_url: string; marked_image_url: string; scene: Record<string, unknown> }>(
      "/api/scenes/preview",
      { method: "POST", body: JSON.stringify(payload) }
    ),
  sceneDetail: (sceneId: string) =>
    request<{ dataset_id: string; image_url: string; scene: Record<string, unknown> }>(
      `/api/scenes/${encodeURIComponent(sceneId)}`
    ),
  tasks: (params: URLSearchParams) =>
    request<{ total: number; items: import("@/types/siteguard").BenchmarkTask[] }>(
      `/api/tasks?${params.toString()}`
    ),
  evaluations: (includeMock = true) =>
    request<import("@/types/siteguard").EvalRunSummary[]>(
      `/api/evaluations?include_mock=${includeMock}`
    ),
  runEvaluation: (payload: Record<string, unknown>) =>
    request<import("@/types/siteguard").EvalRunSummary>("/api/evaluations/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  evaluationDetail: (runId: string) =>
    request<{
      summary: import("@/types/siteguard").EvalRunSummary;
      predictions: import("@/types/siteguard").PredictionRecord[];
    }>(`/api/evaluations/${runId}`),
  insights: (includeMock = false) =>
    request<import("@/types/siteguard").InsightsData>(
      `/api/analytics/insights?include_mock=${includeMock}`
    ),
  settings: () => request<import("@/types/siteguard").SettingsStatus>("/api/settings/status"),
};
