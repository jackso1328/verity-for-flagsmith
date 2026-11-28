export type VerificationStatus = "GREEN" | "YELLOW" | "RED" | "UNKNOWN";

export type FaultMode =
  | "none"
  | "case_mismatch"
  | "missing_variant_key"
  | "unidentified_conversion"
  | "dropped_events";

export type ExecutionMode = "sandbox_simulation" | "live_flagsmith";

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
