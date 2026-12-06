export interface OverviewData {
  total_datasets: number;
  total_scenes: number;
  total_valid_tasks: number;
  evaluated_models_real: number;
  completed_experiments_real: number;
  completed_experiments_mock: number;
  category_distribution: Record<string, number>;
  difficulty_distribution: Record<string, number>;
  recent_experiments: EvalRunSummary[];
  datasets: DatasetSummary[];
}

export interface DatasetSummary {
  dataset_id: string;
  name: string;
  total_scenes: number;
  accepted_tasks: number;
  rejected_tasks: number;
  acceptance_rate: number;
  created_at: string;
  quality_report?: QualityReport;
}

export interface QualityReport {
  dataset_id: string;
  total_scenes: number;
  total_generated_tasks: number;
  accepted_tasks: number;
  rejected_tasks: number;
  acceptance_rate: number;
  rejection_reasons: Record<string, number>;
  category_distribution: Record<string, number>;
  difficulty_distribution: Record<string, number>;
}

export interface BenchmarkTask {
  task_id: string;
  dataset_id?: string;
  scene_id: string;
  image_filename: string;
  image_url?: string;
  category: string;
  difficulty: string;
  question: string;
  answer_type: string;
  choices?: string[] | null;
  reference_answer: string | number;
  evidence_object_ids: string[];
  evidence_bboxes: number[][];
  is_counterfactual: boolean;
  counterfactual_variant?: string | null;
  validation: {
    status: string;
    checks_passed: string[];
    rejection_reasons: string[];
    independent_answer: unknown;
  };
}

export interface EvalRunSummary {
  config: {
    run_id: string;
    dataset_id: string;
    provider: string;
    model_name: string;
    is_mock: boolean;
    blind?: boolean;
    perturbation?: string | null;
    created_at: string;
  };
  status: string;
  total_tasks: number;
  evaluated_tasks: number;
  failed_api_calls: number;
  overall_accuracy: number;
  ci_95_low?: number | null;
  ci_95_high?: number | null;
  category_accuracy: Record<string, number>;
  difficulty_accuracy: Record<string, number>;
  accuracy_by_occlusion: Record<string, number>;
  accuracy_by_object_count: Record<string, number>;
  error_distribution: Record<string, number>;
  avg_latency_ms: number;
  total_cost_usd?: number | null;
  precision_binary?: number | null;
  recall_binary?: number | null;
  f1_binary?: number | null;
}

export interface PredictionRecord {
  run_id: string;
  task_id: string;
  scene_id: string;
  category: string;
  difficulty: string;
  question: string;
  reference_answer: string | number;
  raw_response: string;
  parsed_answer: string | number | null;
  reasoning_summary?: string | null;
  is_correct: boolean;
  error_category: string;
  latency_ms: number;
  api_error?: string | null;
  min_evidence_visibility: number;
  image_url?: string;
  evidence_bboxes?: number[][];
}

export interface InsightsData {
  dataset_statistics: QualityReport[];
  evaluated_runs: EvalRunSummary[];
  counterfactual_sensitivity: Record<string, Record<string, number>>;
  observed_findings: string[];
  limitations: string[];
  markdown_report: string;
}

export interface SettingsStatus {
  version?: string;
  environment?: string;
  providers: Record<
    string,
    {
      configured: boolean;
      default_model: string;
      env_var?: string;
      note?: string;
    }
  >;
  security?: {
    write_protection_enabled: boolean;
    rate_limit_per_minute: number;
  };
  jobs?: { max_concurrent_jobs: number };
  storage: {
    data_dir: string;
    experiments_dir: string;
    db_path: string;
  };
}

export type JobKind = "dataset_build" | "evaluation" | "inspection";
export type JobStatus = "queued" | "running" | "completed" | "failed";

export interface Job {
  job_id: string;
  kind: JobKind;
  status: JobStatus;
  progress: number;
  message?: string | null;
  dataset_id?: string | null;
  run_id?: string | null;
  params?: Record<string, unknown> | null;
  result?: {
    dataset_id?: string;
    dataset_dir?: string;
    quality_report?: QualityReport;
    run_id?: string;
    summary?: EvalRunSummary;
  } | null;
  error?: string | null;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
}

export interface JobListResponse {
  items: Job[];
  active: number;
}

export type Tristate = "yes" | "no" | "cannot_determine" | null;
export type RiskLevel = "low" | "medium" | "high";

export interface InspectionDetection {
  id: string;
  label: string;
  box: number[] | null; // [x1, y1, x2, y2] on the 1280x720 canvas
  notes?: string | null;
  helmet?: Tristate;
  vest?: Tristate;
  hands_visible?: Tristate;
  visibility?: "full" | "partial" | "mostly_hidden" | null;
  ppe_lookalike?: boolean;
}

export interface ImageQuality {
  width: number;
  height: number;
  brightness: number;
  contrast: number;
  sharpness: number;
  score: number;
  rating: "good" | "fair" | "poor";
  warnings: string[];
}

export interface RobustnessReport {
  perturbation: string;
  image_url: string;
  latency_ms: number | null;
  error: string | null;
  items: { item: string; clean: unknown; degraded: unknown; changed: boolean }[];
  stable: number;
  total: number;
  stable_ratio: number | null;
}

export interface InspectionCheck {
  category: string;
  question: string;
  answer: string | null;
  reasoning: string | null;
}

export interface InspectionViolation {
  type: string;
  severity: RiskLevel;
  description: string;
  object_ids: string[];
}

export interface ImageInspection {
  inspection_id: string;
  image_url: string;
  canvas: [number, number];
  content_rect: number[];
  original_size: [number, number];
  provider: string;
  model_name: string;
  is_mock: boolean;
  quality: ImageQuality;
  robustness: RobustnessReport | null;
  occlusion: OcclusionReport | null;
  latency_ms: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  estimated_cost_usd: number | null;
  error: string | null;
  raw_text: string | null;
  summary: string | null;
  overall_risk: RiskLevel | null;
  counts: Record<string, number>;
  ppe: {
    workers_detected: number;
    compliant: number;
    missing_ppe: number;
    undetermined: number;
    lookalikes: number;
    occluded: number;
  };
  detections: InspectionDetection[];
  checks: InspectionCheck[];
  violations: InspectionViolation[];
}

export interface OcclusionReport {
  image_url: string | null;
  items: {
    marker: string;
    worker_id: string;
    clean_helmet: Tristate;
    occluded_helmet: Tristate;
    abstained: boolean;
    reasoning: string | null;
  }[];
  abstained: number;
  total: number;
  abstention_rate: number | null;
  error: string | null;
}

export type TruthValue = "yes" | "no" | "unclear";

export interface RealLabels {
  true_counts: { workers?: number | null; forklifts?: number | null; pallets?: number | null };
  workers: { id: string; is_worker: boolean; helmet: TruthValue; vest: TruthValue }[];
}

export interface RealLabelScore {
  inspection_id: string;
  items: { category: string; item: string; truth: unknown; predicted: unknown; correct: boolean }[];
  category_correct: Record<string, number>;
  category_total: Record<string, number>;
  false_positive_workers: number;
  missed_workers: number | null;
  abstentions: number;
}

export interface RealValidationSummary {
  photos: {
    inspection_id: string;
    model_name: string;
    provider: string;
    image_url: string | null;
    created_at: string;
    category_correct: Record<string, number>;
    category_total: Record<string, number>;
    false_positive_workers: number;
    missed_workers: number | null;
  }[];
  models: {
    model_name: string;
    provider: string;
    photos: number;
    real_overall: number | null;
    synthetic_overall: number | null;
    synthetic_run_id: string | null;
    categories: {
      category: string;
      real_correct: number;
      real_total: number;
      real_accuracy: number | null;
      synthetic_accuracy: number | null;
      gap: number | null;
    }[];
    false_positive_workers: number;
    missed_workers: number;
  }[];
}

export interface HumanTask {
  task_id: string;
  category: string;
  question: string;
  answer_type: string;
  choices: string[] | null;
  image_url: string;
}
