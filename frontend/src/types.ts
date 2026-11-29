export type VerificationStatus = "GREEN" | "YELLOW" | "RED" | "UNKNOWN";

export type FaultMode =
  | "none"
  | "case_mismatch"
  | "missing_variant_key"
  | "unidentified_conversion"
  | "dropped_events";

export type ExecutionMode =
  | "sandbox_simulation"
  | "live_flagsmith"
  | "observational_evidence";

export type DataProvenance =
  | "flagsmith_api"
  | "warehouse"
  | "verity_calculated"
  | "user_supplied"
  | "unavailable";

export type WorkspaceScreen =
  | "entry"
  | "demo_walkthrough"
  | "demo"
  | "live_wizard"
  | "live";

export type DemoNavPage =
  | "demo_overview"
  | "demo_canary"
  | "demo_peek"
  | "demo_ci";

export type LiveNavPage =
  | "live_overview"
  | "live_experiments"
  | "live_canary"
  | "live_peek"
  | "live_ci"
  | "live_settings";

export type AuthScheme = "Api-Key" | "Token";

export interface CheckResult {
  name: string;
  status: VerificationStatus;
  summary: string;
  required: boolean;
  details: Record<string, string>;
}

export interface CanarySpec {
  experiment_name: string;
  feature_name: string;
  expected_event_name: string;
  control_key: string;
  treatment_key: string;
  exposures_per_variant: number;
  control_conversion_rate: number;
  treatment_conversion_rate: number;
  fault_mode: FaultMode;
  seed: number;
}

export interface CanaryDiscrepancy {
  category: string;
  expected: string;
  observed: string;
  likely_cause: string;
}

export interface CanaryReport {
  mode: ExecutionMode;
  status: VerificationStatus;
  spec: CanarySpec;
  summary: string;
  target_environment_name?: string | null;
  writes_synthetic_events?: boolean;
  attribution_verified?: boolean;
  events_generated: number;
  events_accepted: number;
  events_rejected: number;
  emitted_event_counts?: Record<string, number>;
  expected_exposures: Record<string, number>;
  observed_exposures: Record<string, number>;
  expected_conversions: Record<string, number>;
  observed_attributed_conversions: Record<string, number>;
  observed_event_names: string[];
  discrepancies: CanaryDiscrepancy[];
  limitations?: string[];
  checks: CheckResult[];
  generated_at: string;
}

export interface PeekSimulationConfig {
  simulations: number;
  baseline_rate: number;
  max_n_per_arm: number;
  looks: number;
  alpha: number;
  seed: number;
}

export interface WilsonInterval {
  lower: number;
  upper: number;
  confidence: number;
}

export interface PolicyResult {
  key: string;
  label: string;
  evaluated_looks: number;
  per_look_alpha: number;
  false_positives: number;
  simulations: number;
  empirical_false_positive_rate: number;
  wilson_95_ci: WilsonInterval;
}

export interface PeekSimulationResult {
  config: PeekSimulationConfig;
  look_schedule: number[];
  min_expected_cell_count: number;
  insufficient_sample_looks: number;
  fixed_horizon: PolicyResult;
  repeated_peeking: PolicyResult;
  bonferroni_peeking: PolicyResult;
}

export interface ExperimentDecisionInput {
  experiment_name: string;
  control_visitors: number;
  control_conversions: number;
  treatment_visitors: number;
  treatment_conversions: number;
  planned_n_per_arm: number;
  looks_performed: number;
  nominal_alpha: number;
  expected_treatment_traffic_share: number;
  reported_win_probability: number | null;
  lower_is_better?: boolean;
  simulations: number;
  seed: number;
}

export interface PeekDecisionReport {
  experiment_name: string;
  metric_name?: string | null;
  control_variant_key?: string;
  treatment_variant_key?: string;
  data_provenance?: string;
  policy_provenance?: string;
  status: VerificationStatus;
  headline: string;
  recommendation: string;
  control_rate: number;
  treatment_rate: number;
  relative_lift_pct: number | null;
  sample_progress_pct: number | null;
  srm_p_value: number | null;
  flagsmith_bayesian_win_prob?: number | null;
  observed_one_sided_p_value: number | null;
  bonferroni_alpha: number | null;
  simulated_unadjusted_fp_rate: number | null;
  simulated_fixed_horizon_fp_rate: number | null;
  simulation: PeekSimulationResult | null;
  limitations?: string[];
  checks: CheckResult[];
  generated_at: string;
}

export interface VerityVerdictReport {
  experiment_name: string;
  mode: ExecutionMode;
  status: VerificationStatus;
  headline: string;
  explanation: string;
  recommendation: string;
  passed_checks?: string[];
  failed_checks?: string[];
  warning_checks?: string[];
  unknown_checks?: string[];
  canary: CanaryReport;
  peek_guard: PeekDecisionReport;
  checks: CheckResult[];
  generated_at: string;
}

export interface ScenarioPreset {
  id: string;
  title: string;
  subtitle: string;
  expected_verdict: VerificationStatus;
  canary_spec: CanarySpec;
  decision_input: ExperimentDecisionInput;
}

export interface PresetsResponse {
  flagsmith_configured: boolean;
  missing_flagsmith_vars: string[];
  presets: ScenarioPreset[];
}

export interface HealthReport {
  service: string;
  version: string;
  status: VerificationStatus;
  checks: CheckResult[];
  generated_at: string;
}

/* ==========================================================================
   Live Flagsmith Workspace Types (Sanitized — never contain raw secrets)
   ========================================================================== */

export interface OrganisationInfo {
  id: number;
  name: string;
}

export interface ProjectInfo {
  id: number;
  name: string;
  organisation: number | null;
}

export interface RedactedEnvironmentInfo {
  id: number;
  name: string;
  project: number | null;
  key_hint: string;
  looks_like_production: boolean;
}

export interface WarehouseConnectionInfo {
  id: number;
  warehouse_type: string;
  status: string;
  status_detail?: string | null;
  name: string;
  total_events_received: number | null;
  unique_events_count?: number | null;
  last_event_received_at: string | null;
}

export interface MultivariateOptionInfo {
  id: number | null;
  key: string | null;
  string_value: string | null;
  default_percentage_allocation: number | null;
}

export interface ExperimentFeatureInfo {
  id: number;
  name: string;
  type: string | null;
  initial_value: string | number | boolean | null;
  multivariate_options: MultivariateOptionInfo[];
}

export interface ExperimentMetricInfo {
  id: number | null;
  metric: number | null;
  metric_name: string | null;
  aggregation: string | null;
  direction: string | null;
  expected_direction: string | null;
}

export interface ExperimentSummary {
  id: number;
  name: string;
  status: string;
  hypothesis: string;
  feature: number | ExperimentFeatureInfo | null;
  metrics: ExperimentMetricInfo[];
  started_at: string | null;
  ended_at: string | null;
}

export interface VariantObservedCounts {
  variant_key: string;
  exposures: number;
  total_metric_sum: float | number;
  win_probability: number | null;
  relative_lift: number | null;
}

type float = number;

export interface LiveVariantResultRow {
  variant_key: string;
  is_control: boolean;
  configured_allocation_pct: number | null;
  has_source_stats: boolean;
  exposures_n: number | null;
  raw_metric_sum: number | null;
  raw_sum_squares: number | null;
  mean_value: number | null;
  conversion_count: number | null;
  conversion_rate: number | null;
  bayesian_chance_to_win: number | null;
  bayesian_lift: number | null;
  bayesian_ci_low: number | null;
  bayesian_ci_high: number | null;
  provenance: DataProvenance;
}

export interface LiveMetricAnalysisView {
  metric_id: number;
  metric_name: string;
  aggregation: string;
  direction: string;
  expected_direction: string;
  event_name: string | null;
  event_name_provenance: DataProvenance;
  results_present: boolean;
  peek_guard_compatible: boolean;
  compatibility_status:
    | "compatible"
    | "unsupported_aggregation"
    | "missing_definition"
    | "missing_variant_results"
    | "invalid_counts";
  compatibility_explanation: string;
  transformation_note: string | null;
  variants: LiveVariantResultRow[];
  selected_control_key: string;
  selected_treatment_key: string | null;
  expected_treatment_traffic_share: number | null;
  traffic_share_provenance: DataProvenance;
  lower_is_better: boolean;
  mapped_control_visitors: number | null;
  mapped_control_conversions: number | null;
  mapped_treatment_visitors: number | null;
  mapped_treatment_conversions: number | null;
  mapped_bayesian_win_prob: number | null;
}

export interface LiveExperimentDataView {
  experiment_id: number;
  name: string;
  status: string;
  hypothesis: string;
  started_at: string | null;
  ended_at: string | null;
  feature_id: number | null;
  feature_name: string | null;
  control_value: string | null;
  configured_variants: string[];
  unkeyed_multivariate_options: number;
  variant_allocations_pct: Record<string, number>;
  rollout_enabled: boolean | null;
  rollout_percentage: number | null;
  metrics: ExperimentMetricInfo[];
  exposures_accessible: boolean;
  exposures_as_of: string | null;
  excluded_quarantined_identities: number | null;
  exposures_by_variant: Record<string, number>;
  warehouse_distinct_events: string[];
  results_accessible: boolean;
  results_unavailable_reason: string | null;
  missing_data_source: string | null;
  results_as_of: string | null;
  results_is_final: boolean;
  srm_p_value: number | null;
  srm_provenance: DataProvenance;
  metric_views: LiveMetricAnalysisView[];
  selected_metric_id: number | null;
  selected_metric: LiveMetricAnalysisView | null;
  selected_treatment_key: string | null;
  variant_counts: VariantObservedCounts[];
  can_populate_peek_guard: boolean;
  mapped_control_visitors: number | null;
  mapped_control_conversions: number | null;
  mapped_treatment_visitors: number | null;
  mapped_treatment_conversions: number | null;
  mapped_reported_win_prob: number | null;
  expected_treatment_traffic_share: number | null;
  provenance_summary: Record<string, DataProvenance>;
}

export interface VerificationRecord {
  verification_type: "canary_synthetic" | "canary_observational" | "peek_guard";
  recorded_at: string;
  project_id: number | null;
  environment_id: number | null;
  environment_name: string | null;
  experiment_id: number | null;
  experiment_name: string | null;
  metric_id: number | null;
  metric_name: string | null;
  treatment_key: string | null;
  execution_mode: string;
  checks: CheckResult[];
  evidence_summary: string;
  status: VerificationStatus;
  limitations: string[];
  stale: boolean;
  stale_reason: string | null;
}

export interface LiveConnectRequest {
  use_server_env?: boolean;
  api_url?: string;
  admin_api_key?: string;
  auth_scheme?: AuthScheme;
  environment_key?: string;
  environment_name?: string;
}

export interface LiveSelectRequest {
  project_id?: number | null;
  environment_id?: number | null;
  manual_environment_key?: string;
  manual_environment_name?: string;
  experiment_id?: number | null;
  metric_id?: number | null;
  treatment_key?: string | null;
}

export interface LiveCanaryGuardedRequest {
  spec: CanarySpec;
  confirm_synthetic_ingestion: boolean;
  confirm_non_production_target: boolean;
}

export interface LivePeekEvaluateRequest {
  planned_n_per_arm: number;
  looks_performed: number;
  nominal_alpha?: number;
  simulations?: number;
  seed?: number;
}

export interface LiveSessionStateResponse {
  connected: boolean;
  server_env_available: boolean;
  api_url: string | null;
  auth_scheme: string | null;
  connection_status: VerificationStatus;
  connection_checks: CheckResult[];
  organisations: OrganisationInfo[];
  projects: ProjectInfo[];
  environments: RedactedEnvironmentInfo[];
  warehouses: WarehouseConnectionInfo[];
  experiments: ExperimentSummary[];
  selected_project_id: number | null;
  selected_environment_id: number | null;
  selected_environment_name: string | null;
  selected_environment_is_production: boolean;
  has_selected_environment_key: boolean;
  selected_experiment_id: number | null;
  selected_metric_id: number | null;
  selected_treatment_key: string | null;
  verification_records: VerificationRecord[];
  limitations: string[];
}

export interface LiveWorkspaceOverviewResponse {
  session: LiveSessionStateResponse;
  selected_experiment_data: LiveExperimentDataView | null;
  peek_decision: PeekDecisionReport | null;
  latest_canary_report: CanaryReport | null;
  latest_observational_report: CanaryReport | null;
  verification_records: VerificationRecord[];
  overall_status: VerificationStatus;
  headline: string;
  explanation: string;
  recommendation: string;
  passed_checks: string[];
  failed_checks: string[];
  warning_checks: string[];
  unknown_checks: string[];
  checks: CheckResult[];
}
