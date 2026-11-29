import { useEffect, useState } from "react";
import {
  evaluateVerdict,
  fetchHealth,
  fetchPresets,
  runCanary,
  runPeekAnalyze,
  runPeekSimulation,
} from "./api";
import { AppSidebar, type NavPage } from "./components/AppSidebar";
import { ErrorState } from "./components/States";
import { Topbar } from "./components/Topbar";
import { CanaryPage } from "./pages/CanaryPage";
import { FlagsmithCiPage } from "./pages/FlagsmithCiPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PeekGuardPage } from "./pages/PeekGuardPage";
import type {
  CanaryReport,
  CanarySpec,
  ExecutionMode,
  ExperimentDecisionInput,
  HealthReport,
  PeekDecisionReport,
  PeekSimulationConfig,
  PeekSimulationResult,
  ScenarioPreset,
  VerityVerdictReport,
} from "./types";

export default function App() {
  const [activePage, setActivePage] = useState<NavPage>("overview");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [presets, setPresets] = useState<ScenarioPreset[]>([]);
  const [flagsmithConfigured, setFlagsmithConfigured] = useState(false);
  const [missingVars, setMissingVars] = useState<string[]>([]);

  const [selectedPresetId, setSelectedPresetId] = useState("checkout_peeking_yellow");
  const [overviewMode, setOverviewMode] = useState<ExecutionMode>("sandbox_simulation");
  const [verdict, setVerdict] = useState<VerityVerdictReport | null>(null);
  const [verdictLoading, setVerdictLoading] = useState(true);

  const [canaryMode, setCanaryMode] = useState<ExecutionMode>("sandbox_simulation");
  const [canarySpec, setCanarySpec] = useState<CanarySpec>({
    experiment_name: "checkout-canary",
    feature_name: "checkout_design_canary",
    expected_event_name: "purchase",
    control_key: "control",
    treatment_key: "redesign",
    exposures_per_variant: 500,
    control_conversion_rate: 0.1,
    treatment_conversion_rate: 0.14,
    fault_mode: "none",
    seed: 42,
  });
  const [canaryReport, setCanaryReport] = useState<CanaryReport | null>(null);
  const [canaryLoading, setCanaryLoading] = useState(false);

  const [simConfig, setSimConfig] = useState<PeekSimulationConfig>({
    simulations: 5000,
    baseline_rate: 0.1,
    max_n_per_arm: 1000,
    looks: 10,
    alpha: 0.05,
    seed: 42,
  });
  const [simResult, setSimResult] = useState<PeekSimulationResult | null>(null);
  const [simLoading, setSimLoading] = useState(false);

  const [decisionInput, setDecisionInput] = useState<ExperimentDecisionInput>({
    experiment_name: "checkout-redesign",
    control_visitors: 1000,
    control_conversions: 100,
    treatment_visitors: 1000,
    treatment_conversions: 122,
    planned_n_per_arm: 2500,
    looks_performed: 7,
    nominal_alpha: 0.05,
    expected_treatment_traffic_share: 0.5,
    reported_win_probability: 0.96,
    simulations: 2000,
    seed: 42,
  });
  const [decisionReport, setDecisionReport] = useState<PeekDecisionReport | null>(null);
  const [decisionLoading, setDecisionLoading] = useState(false);

  const [healthReport, setHealthReport] = useState<HealthReport | null>(null);
  const [healthLoading, setHealthLoading] = useState(false);
  const [lastCheckWasDeep, setLastCheckWasDeep] = useState(false);

  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      setVerdictLoading(true);
      try {
        const meta = await fetchPresets();
        setPresets(meta.presets);
        setFlagsmithConfigured(meta.flagsmith_configured);
        setMissingVars(meta.missing_flagsmith_vars);

        const initial = meta.presets[0];
        if (initial) {
          setSelectedPresetId(initial.id);
          const v = await evaluateVerdict(
            "sandbox_simulation",
            initial.canary_spec,
            initial.decision_input,
          );
          setVerdict(v);
          setCanaryReport(v.canary);
          setDecisionReport(v.peek_guard);
          setSimResult(v.peek_guard.simulation);
        }

        const shallow = await fetchHealth(false);
        setHealthReport(shallow);
        setLastCheckWasDeep(false);
      } catch (err) {
        setErrorMessage(err instanceof Error ? err.message : String(err));
      } finally {
        setVerdictLoading(false);
      }
    })();
  }, []);

  async function handleSelectPreset(preset: ScenarioPreset, mode: ExecutionMode) {
    setSelectedPresetId(preset.id);
    setVerdictLoading(true);
    setErrorMessage(null);
    try {
      const next = await evaluateVerdict(
        mode,
        preset.canary_spec,
        preset.decision_input,
      );
      setVerdict(next);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setVerdictLoading(false);
    }
  }

  async function handleRunCanary() {
    setCanaryLoading(true);
    setErrorMessage(null);
    try {
      const res = await runCanary(canaryMode, canarySpec);
      setCanaryReport(res);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setCanaryLoading(false);
    }
  }

  async function handleRunSimulation() {
    setSimLoading(true);
    setErrorMessage(null);
    try {
      const res = await runPeekSimulation(simConfig);
      setSimResult(res);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setSimLoading(false);
    }
  }

  async function handleAnalyzeExperiment() {
    setDecisionLoading(true);
    setErrorMessage(null);
    try {
      const res = await runPeekAnalyze(decisionInput);
      setDecisionReport(res);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setDecisionLoading(false);
    }
  }

  async function handleRunHealthCheck(deep: boolean) {
    setHealthLoading(true);
    setErrorMessage(null);
    try {
      const res = await fetchHealth(deep);
      setHealthReport(res);
      setLastCheckWasDeep(deep);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setHealthLoading(false);
    }
  }

  return (
    <div className="app-layout">
      <AppSidebar
        activePage={activePage}
        onNavigate={setActivePage}
        flagsmithConfigured={flagsmithConfigured}
        missingVarsCount={missingVars.length}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="workspace">
        <Topbar
          activePage={activePage}
          flagsmithConfigured={flagsmithConfigured}
          healthStatus={healthReport?.status ?? null}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          onNavigate={setActivePage}
        />

        <main className="main-content">
          {errorMessage && (
            <ErrorState
              message={errorMessage}
              onDismiss={() => setErrorMessage(null)}
            />
          )}

          {activePage === "overview" && (
            <OverviewPage
              presets={presets}
              selectedPresetId={selectedPresetId}
              evalMode={overviewMode}
              onChangeEvalMode={setOverviewMode}
              onSelectPreset={(preset, mode) =>
                void handleSelectPreset(preset, mode)
              }
              verdict={verdict}
              loading={verdictLoading}
              flagsmithConfigured={flagsmithConfigured}
            />
          )}

          {activePage === "canary" && (
            <CanaryPage
              mode={canaryMode}
              onChangeMode={setCanaryMode}
              spec={canarySpec}
              onChangeSpec={setCanarySpec}
              onRunCanary={() => void handleRunCanary()}
              report={canaryReport}
              loading={canaryLoading}
              flagsmithConfigured={flagsmithConfigured}
            />
          )}

          {activePage === "peek" && (
            <PeekGuardPage
              simConfig={simConfig}
              onChangeSimConfig={setSimConfig}
              onRunSimulation={() => void handleRunSimulation()}
              simResult={simResult}
              simLoading={simLoading}
              decisionInput={decisionInput}
              onChangeDecisionInput={setDecisionInput}
              onAnalyzeExperiment={() => void handleAnalyzeExperiment()}
              decisionReport={decisionReport}
              decisionLoading={decisionLoading}
            />
          )}

          {activePage === "ci" && (
            <FlagsmithCiPage
              flagsmithConfigured={flagsmithConfigured}
              missingVars={missingVars}
              healthReport={healthReport}
              healthLoading={healthLoading}
              lastCheckWasDeep={lastCheckWasDeep}
              onRunHealthCheck={(deep) => void handleRunHealthCheck(deep)}
            />
          )}
        </main>
      </div>
    </div>
  );
}
