import os

content = '''import axios from "axios";

export interface ExperimentSummary {
  experiment_id: string;
  dataset_id: string;
  dataset_version: string;
  ocr_model: string;
  ocr_version: string;
  software_version: string;
  seed: number;
  created_at: string;
  sample_count: number;
  success_count: number;
  failure_count: number;
  aggregate_metrics: {
    mean_cer: number | null;
    mean_wer: number | null;
    exact_match_rate: number;
    mean_field_accuracy: number | null;
    success_rate: number;
  };
  per_scenario_metrics: Record<string, any>;
}

export interface ExperimentDetail extends ExperimentSummary {
  scenarios: any[];
  per_scenario_metrics: Record<string, any>;
}

export interface ExperimentResultItem {
  sample_id: string;
  scenario_name: string;
  scenario_params: Record<string, any>;
  success: boolean;
  error: string | null;
  cer: number | null;
  wer: number | null;
  exact_match: boolean;
  field_accuracy: number | null;
  field_coverage: number | null;
  latency_ms: number | null;
  quality_score: number | null;
  quality_category: string | null;
  extracted_text: string | null;
}

export interface ExperimentComparison {
  baseline_id: string;
  candidate_id: string;
  baseline_model: string;
  candidate_model: string;
  aggregate_deltas: {
    mean_cer_delta: number | null;
    mean_wer_delta: number | null;
    mean_field_accuracy_delta: number | null;
    mean_latency_ms_delta: number | null;
  };
  baseline_aggregate: {
    mean_cer: number | null;
    mean_wer: number | null;
    exact_match_rate: number;
    mean_field_accuracy: number | null;
    success_rate: number;
  };
  candidate_aggregate: {
    mean_cer: number | null;
    mean_wer: number | null;
    exact_match_rate: number;
    mean_field_accuracy: number | null;
    success_rate: number;
  };
}

export interface OCRResult {
  model_name: string;
  model_version: string;
  full_text: string;
  mean_confidence: number | null;
  latency_ms: number;
}

export interface QualityAnalysis {
  properties: {
    width: number;
    height: number;
    aspect_ratio: number;
    colour_mode: string;
    file_format: string;
    resolution_category: string;
    file_size_bytes: number;
  };
  blur: {
    laplacian_variance: number;
    blur_score: number;
    is_blurry: boolean;
  };
  brightness: {
    mean_brightness: number;
    brightness_std: number;
    underexposed: boolean;
    overexposed: boolean;
    dark_pixel_ratio: number;
    bright_pixel_ratio: number;
  };
  contrast: {
    grayscale_contrast: number;
    dynamic_range: number;
    low_contrast: boolean;
  };
  usability: {
    resolution_suitable: boolean;
    blur_warning: boolean;
    brightness_warning: boolean;
    contrast_warning: boolean;
    warnings: string[];
    overall_score: number;
    quality_category: string;
    explanation: string;
  };
}

export interface UploadResponse {
  success: boolean;
  message: string;
  data: any;
}

export interface HealthCheck {
  status: string;
  app_name: string;
  version: string;
  environment: string;
}

export interface FieldExtractionResult {
  field_name: string;
  extraction_status: "exact" | "normalized" | "partial" | "missing" | "incorrect";
  expected_normalized: string;
  extracted_raw: string | null;
  extracted_normalized: string | null;
  match_detail: string;
}

export interface BenchmarkConfig {
  sample_count: number;
  seed: number;
  scenarios: string[];
}

const BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export const apiClient = axios.create({
  baseURL: BASE_URL,
  timeout: 60000,
  headers: {
    "Content-Type": "multipart/form-data",
  },
});

// Experiment API methods
export const experimentApi = {
  listExperiments: (limit = 50) => apiClient.get(`/api/v1/experiments?limit=${limit}`),
  getExperiment: (experimentId: string) => apiClient.get(`/api/v1/experiments/${experimentId}`),
  getExperimentResults: (experimentId: string) => apiClient.get(`/api/v1/experiments/${experimentId}/results`),
  compareExperiments: (baselineId: string, candidateId: string) =>
    apiClient.get(`/api/v1/experiments/compare?baseline_id=${baselineId}&candidate_id=${candidateId}`),
  runExperiment: (payload: {
    ocr_model: string;
    sample_count: number;
    seed: number;
    scenarios?: any[];
  }) => apiClient.post("/api/v1/experiments/run", payload),
};

// OCR API methods
export const ocrApi = {
  analyze: (file: File, ocrModel: string = "rapidocr") =>
    apiClient.post("/api/v1/ocr/analyze", file, {
      data: { ocr_model: ocrModel },
      onUploadProgress: (progress: { loaded: number; total: number }) => {
        console.log(`Upload progress: ${progress.loaded} / ${progress.total}`);
      },
    }),
};

// Quality API methods
export const qualityApi = {
  analyze: (file: File) => apiClient.post("/api/v1/quality/analyze", file),
};

// Scenario API methods
export const scenarioApi = {
  preview: (file: File, scenarioType: string, params: Record<string, any>, seed: number, inputId?: string) =>
    apiClient.post("/api/v1/scenarios/preview", file, {
      data: {
        scenario_type: scenarioType,
        params: JSON.stringify(params),
        seed,
        input_id: inputId,
      },
      onUploadProgress: (progress: { loaded: number; total: number }) => {
        console.log(`Upload progress: ${progress.loaded} / ${progress.total}`);
      },
    }),
};

// Comparison API method
export const comparisonApi = {
  healthCheck: () => apiClient.get("/health"),
};
'''

os.makedirs(os.path.dirname('C:/Users/OMEN/Downloads/M.Tech files/Github Repos/TrustBench/trustbench-dashboard/src/api/'), exist_ok=True)
with open('C:/Users/OMEN/Downloads/M.Tech files/Github Repos/TrustBench/trustbench-dashboard/src/api/client.ts', 'w') as f:
    f.write(content)
print('File written successfully')