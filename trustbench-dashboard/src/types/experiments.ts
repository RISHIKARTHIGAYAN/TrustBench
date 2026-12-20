export interface OCREngineInfo {
  engine_id: string;
  display_name: string;
  available: boolean;
  version: string | null;
  unavailable_reason: string | null;
  default_config: Record<string, unknown>;
}

export interface ScenarioConfigItem {
  name?: string | null;
  scenario_type: string;
  params: Record<string, unknown>;
}

export interface ExperimentRunRequest {
  ocr_model: string;
  sample_count: number;
  seed: number;
  scenarios?: ScenarioConfigItem[] | null;
  dataset_id?: string | null;
  dataset_version?: string | null;
}

export interface FieldBreakdownItem {
  exact: number;
  normalized: number;
  partial: number;
  missing: number;
  incorrect: number;
  exact_rate: number;
  normalized_rate: number;
}

export interface ConfidenceIntervalItem {
  n: number;
  mean: number | null;
  ci_low: number | null;
  ci_high: number | null;
  confidence: number;
  is_exploratory: boolean;
  note?: string | null;
}

export interface AggregateMetrics {
  sample_count: number;
  success_count: number;
  failure_count: number;
  success_rate: number;
  failure_rate: number;
  mean_cer: number | null;
  mean_wer: number | null;
  exact_match_rate: number;
  mean_field_accuracy: number | null;
  mean_normalized_field_accuracy: number | null;
  mean_field_coverage: number | null;
  mean_latency_ms: number | null;
  median_latency_ms: number | null;
  per_field_breakdown?: Record<string, FieldBreakdownItem>;
  cer_degradation?: number;
  wer_degradation?: number;
  field_accuracy_delta?: number;
}

export interface ExperimentSummaryResponse {
  experiment_id: string;
  dataset_id: string;
  dataset_version: string;
  ocr_model: string;
  ocr_version: string;
  software_version: string;
  evaluation_version?: string | null;
  normalization_config?: Record<string, unknown> | null;
  execution_config?: Record<string, unknown> | null;
  seed: number;
  created_at: string;
  sample_count: number;
  success_count: number;
  failure_count: number;
  aggregate_metrics: AggregateMetrics;
}

export interface ExperimentDetailResponse extends ExperimentSummaryResponse {
  scenarios: ScenarioConfigItem[];
  per_scenario_metrics: Record<string, AggregateMetrics>;
}

export interface FieldDetailItem {
  predicted: string;
  ground_truth: string;
  classification: 'exact' | 'normalized' | 'partial' | 'missing' | 'incorrect' | string;
}

export interface ExperimentResultItem {
  sample_id: string;
  scenario_name: string;
  scenario_params: Record<string, unknown>;
  success: boolean;
  error: string | null;
  cer: number | null;
  wer: number | null;
  exact_match: boolean;
  field_accuracy: number | null;
  normalized_field_accuracy: number | null;
  field_coverage: number | null;
  field_details: Record<string, FieldDetailItem> | null;
  latency_ms: number | null;
  mean_confidence: number | null;
  quality_score: number | null;
  quality_category: string | null;
  extracted_text: string | null;
}

export interface ExperimentCompareResponse {
  baseline_id: string;
  candidate_id: string;
  baseline_model: string;
  candidate_model: string;
  is_paired?: boolean;
  paired_sample_count?: number;
  paired_confidence_intervals?: Record<string, ConfidenceIntervalItem>;
  per_field_deltas?: Record<string, Record<string, number | null>>;
  aggregate_deltas: Record<string, number | null>;
  per_scenario_deltas: Record<string, Record<string, number | null>>;
  baseline_aggregate: AggregateMetrics;
  candidate_aggregate: AggregateMetrics;
}

export interface Dataset {
  dataset_id: string;
  name: string;
  description?: string | null;
  category: string;
  created_at: string;
  updated_at: string;
  current_version: string;
  archived_status: number;
  provenance_metadata?: string | Record<string, unknown>;
  sample_count: number;
}

export interface DatasetVersion {
  version_id: string;
  dataset_id: string;
  version_number: string;
  created_at: string;
  sample_count: number;
  content_hash?: string | null;
  version_notes?: string | null;
}

export interface DatasetSample {
  sample_id: string;
  dataset_version_id: string;
  image_reference?: string | null;
  ground_truth_fields_json?: string | null;
  content_checksum?: string | null;
  creation_timestamp?: string | null;
}

export interface DatasetCreateRequest {
  dataset_id: string;
  name: string;
  description?: string;
  category?: string;
}
