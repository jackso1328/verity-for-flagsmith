export type VerificationStatus = "GREEN" | "YELLOW" | "RED" | "UNKNOWN";

export type FaultMode =
  | "none"
  | "case_mismatch"
  | "missing_variant_key"
  | "unidentified_conversion"
  | "dropped_events";

export type ExecutionMode = "sandbox_simulation" | "live_flagsmith";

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
  events_generated: number;
  events_accepted: number;
  events_rejected: number;
  expected_exposures: Record<string, number>;
  observed_exposures: Record<string, number>;
  expected_conversions: Record<string, number>;
  observed_attributed_conversions: Record<string, number>;
  observed_event_names: string[];
  discrepancies: CanaryDiscrepancy[];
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
  simulations: number;
  seed: number;
}

export interface PeekDecisionReport {
  experiment_name: string;
  status: VerificationStatus;
  headline: string;
  recommendation: string;
  control_rate: number;
  treatment_rate: number;
  relative_lift_pct: number | null;
  sample_progress_pct: number;
  srm_p_value: number;
  observed_one_sided_p_value: number | null;
  bonferroni_alpha: number;
  simulated_unadjusted_fp_rate: number;
  simulated_fixed_horizon_fp_rate: number;
  simulation: PeekSimulationResult;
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
  name: string;
  total_events_received: number | null;
  last_event_received_at: string | null;
}

export interface MultivariateOptionInfo {
  id: number | null;
  key: string | null;
  string_value: string | null;
  percentage_allocation: number | null;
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
  total_metric_sum: number;
  win_probability: number | null;
  relative_lift: number | null;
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
  metrics: ExperimentMetricInfo[];
  results_accessible: boolean;
  results_unavailable_reason: string | null;
  missing_data_source: string | null;
  results_as_of: string | null;
  results_is_final: boolean;
  srm_p_value: number | null;
  variant_counts: VariantObservedCounts[];
  can_populate_peek_guard: boolean;
  mapped_control_visitors: number | null;
  mapped_control_conversions: number | null;
  mapped_treatment_visitors: number | null;
  mapped_treatment_conversions: number | null;
  mapped_reported_win_prob: number | null;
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
}

export interface LiveCanaryGuardedRequest {
  spec: CanarySpec;
  confirm_synthetic_ingestion: boolean;
  confirm_non_production_target: boolean;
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
  limitations: string[];
}

export interface LiveWorkspaceOverviewResponse {
  session: LiveSessionStateResponse;
  selected_experiment_data: LiveExperimentDataView | null;
  peek_decision: PeekDecisionReport | null;
  overall_status: VerificationStatus;
  headline: string;
  explanation: string;
  recommendation: string;
  checks: CheckResult[];
}
