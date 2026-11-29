import { useEffect, useState } from "react";
import {
  connectLiveFlagsmith,
  disconnectLiveSession,
  evaluateLivePeekGuard,
  evaluateVerdict,
  fetchLiveExperimentDetail,
  fetchLiveOverview,
  fetchLiveSession,
  fetchPresets,
  runCanary,
  runGuardedLiveCanary,
  runLiveExperimentEvidenceInspection,
  runPeekAnalyze,
  runPeekSimulation,
  selectLiveResources,
} from "./api";
import { AppSidebar } from "./components/AppSidebar";
import { ErrorState } from "./components/States";
import { Topbar } from "./components/Topbar";
import { DemoCanaryPage } from "./pages/DemoCanaryPage";
import { DemoCiGuidePage } from "./pages/DemoCiGuidePage";
import { DemoOverviewPage } from "./pages/DemoOverviewPage";
import { DemoWalkthroughPage } from "./pages/DemoWalkthroughPage";
import { LiveCanaryPage } from "./pages/LiveCanaryPage";
import { LiveCiPage } from "./pages/LiveCiPage";
import { LiveConnectWizardPage } from "./pages/LiveConnectWizardPage";
import { LiveExperimentsPage } from "./pages/LiveExperimentsPage";
import { LiveOverviewPage } from "./pages/LiveOverviewPage";
import { LivePeekGuardPage } from "./pages/LivePeekGuardPage";
import { LiveSettingsPage } from "./pages/LiveSettingsPage";
import { PeekGuardPage } from "./pages/PeekGuardPage";
import { WorkspaceEntryPage } from "./pages/WorkspaceEntryPage";
import type {
  CanaryReport,
  CanarySpec,
  DemoNavPage,
  ExperimentDecisionInput,
  LiveCanaryGuardedRequest,
  LiveConnectRequest,
  LiveExperimentDataView,
  LiveNavPage,
  LivePeekEvaluateRequest,
  LiveSelectRequest,
  LiveSessionStateResponse,
  LiveWorkspaceOverviewResponse,
  PeekDecisionReport,
  PeekSimulationConfig,
  PeekSimulationResult,
  ScenarioPreset,
  VerityVerdictReport,
  WorkspaceScreen,
} from "./types";

const EMPTY_LIVE_SESSION: LiveSessionStateResponse = {
  connected: false,
  server_env_available: false,
  api_url: null,
  auth_scheme: null,
  connection_status: "UNKNOWN",
  connection_checks: [],
  organisations: [],
  projects: [],
  environments: [],
  warehouses: [],
  experiments: [],
  selected_project_id: null,
  selected_environment_id: null,
  selected_environment_name: null,
  selected_environment_is_production: false,
  has_selected_environment_key: false,
  selected_experiment_id: null,
  selected_metric_id: null,
  selected_treatment_key: null,
  verification_records: [],
  limitations: [],
};

export default function App() {
  const [screen, setScreen] = useState<WorkspaceScreen>("entry");
  const [demoWalkthroughCompleted, setDemoWalkthroughCompleted] =
    useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  /* ========================================================================
     DEMO WORKSPACE STATE (100% isolated — zero Flagsmith network calls)
     ======================================================================== */
  const [demoPage, setDemoPage] = useState<DemoNavPage>("demo_overview");
  const [demoLoaded, setDemoLoaded] = useState(false);
  const [demoPresets, setDemoPresets] = useState<ScenarioPreset[]>([]);
  const [demoPresetId, setDemoPresetId] = useState("checkout_peeking_yellow");
  const [demoVerdict, setDemoVerdict] = useState<VerityVerdictReport | null>(
    null,
  );
  const [demoVerdictLoading, setDemoVerdictLoading] = useState(false);

  const [demoCanarySpec, setDemoCanarySpec] = useState<CanarySpec>({
    experiment_name: "checkout_redesign",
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
  const [demoCanaryReport, setDemoCanaryReport] =
    useState<CanaryReport | null>(null);
  const [demoCanaryLoading, setDemoCanaryLoading] = useState(false);

  const [demoSimConfig, setDemoSimConfig] = useState<PeekSimulationConfig>({
    simulations: 5000,
    baseline_rate: 0.1,
    max_n_per_arm: 1000,
    looks: 10,
    alpha: 0.05,
    seed: 42,
  });
  const [demoSimResult, setDemoSimResult] =
    useState<PeekSimulationResult | null>(null);
  const [demoSimLoading, setDemoSimLoading] = useState(false);

  const [demoDecisionInput, setDemoDecisionInput] =
    useState<ExperimentDecisionInput>({
      experiment_name: "checkout_redesign",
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
  const [demoDecisionReport, setDemoDecisionReport] =
    useState<PeekDecisionReport | null>(null);
  const [demoDecisionLoading, setDemoDecisionLoading] = useState(false);

  /* ========================================================================
     LIVE WORKSPACE STATE (Backed strictly by real Flagsmith API responses)
     ======================================================================== */
  const [livePage, setLivePage] = useState<LiveNavPage>("live_overview");
  const [liveSession, setLiveSession] =
    useState<LiveSessionStateResponse>(EMPTY_LIVE_SESSION);
  const [liveOverview, setLiveOverview] =
    useState<LiveWorkspaceOverviewResponse | null>(null);
  const [liveExperimentData, setLiveExperimentData] =
    useState<LiveExperimentDataView | null>(null);
  const [liveLoading, setLiveLoading] = useState(false);

  const [liveCanarySpec, setLiveCanarySpec] = useState<CanarySpec>({
    experiment_name: "live-canary",
    feature_name: "verity_canary_flag",
    expected_event_name: "purchase",
    control_key: "control",
    treatment_key: "treatment",
    exposures_per_variant: 50,
    control_conversion_rate: 0.1,
    treatment_conversion_rate: 0.14,
    fault_mode: "none",
    seed: 42,
  });
  const [liveSyntheticCanaryReport, setLiveSyntheticCanaryReport] =
    useState<CanaryReport | null>(null);
  const [liveObservationalReport, setLiveObservationalReport] =
    useState<CanaryReport | null>(null);
  const [liveCanaryLoading, setLiveCanaryLoading] = useState(false);

  const [liveManualInput, setLiveManualInput] =
    useState<ExperimentDecisionInput>({
      experiment_name: "manual-snapshot",
      control_visitors: 500,
      control_conversions: 50,
      treatment_visitors: 500,
      treatment_conversions: 60,
      planned_n_per_arm: 2000,
      looks_performed: 5,
      nominal_alpha: 0.05,
      expected_treatment_traffic_share: 0.5,
      reported_win_probability: null,
      simulations: 2000,
      seed: 42,
    });
  const [liveDecisionReport, setLiveDecisionReport] =
    useState<PeekDecisionReport | null>(null);
  const [liveDecisionLoading, setLiveDecisionLoading] = useState(false);

  const [liveSimConfig, setLiveSimConfig] = useState<PeekSimulationConfig>({
    simulations: 5000,
    baseline_rate: 0.1,
    max_n_per_arm: 1000,
    looks: 10,
    alpha: 0.05,
    seed: 42,
  });
  const [liveSimResult, setLiveSimResult] =
    useState<PeekSimulationResult | null>(null);
  const [liveSimLoading, setLiveSimLoading] = useState(false);

  /* ========================================================================
     DEMO ACTIONS
     ======================================================================== */
  async function ensureDemoInitialized() {
    if (demoLoaded) return;
    setDemoVerdictLoading(true);
    setErrorMessage(null);
    try {
      const meta = await fetchPresets();
      setDemoPresets(meta.presets);
      const initial = meta.presets[0];
      if (initial) {
        setDemoPresetId(initial.id);
        const v = await evaluateVerdict(
          "sandbox_simulation",
          initial.canary_spec,
          initial.decision_input,
        );
        setDemoVerdict(v);
        setDemoCanaryReport(v.canary);
        setDemoDecisionReport(v.peek_guard);
        setDemoSimResult(v.peek_guard.simulation);
      }
      setDemoLoaded(true);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setDemoVerdictLoading(false);
    }
  }

  function handleEnterDemoMode() {
    setErrorMessage(null);
    if (demoWalkthroughCompleted) {
      setScreen("demo");
      void ensureDemoInitialized();
    } else {
      setScreen("demo_walkthrough");
    }
  }

  function handleCompleteWalkthrough() {
    setDemoWalkthroughCompleted(true);
    setScreen("demo");
    void ensureDemoInitialized();
  }

  async function handleSelectDemoPreset(preset: ScenarioPreset) {
    setDemoPresetId(preset.id);
    setDemoVerdictLoading(true);
    setErrorMessage(null);
    try {
      const next = await evaluateVerdict(
        "sandbox_simulation",
        preset.canary_spec,
        preset.decision_input,
      );
      setDemoVerdict(next);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setDemoVerdictLoading(false);
    }
  }

  async function handleRunDemoCanary() {
    setDemoCanaryLoading(true);
    setErrorMessage(null);
    try {
      const res = await runCanary("sandbox_simulation", demoCanarySpec);
      setDemoCanaryReport(res);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setDemoCanaryLoading(false);
    }
  }

  async function handleRunDemoSim() {
    setDemoSimLoading(true);
    setErrorMessage(null);
    try {
      const res = await runPeekSimulation(demoSimConfig);
      setDemoSimResult(res);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setDemoSimLoading(false);
    }
  }

  async function handleAnalyzeDemoDecision() {
    setDemoDecisionLoading(true);
    setErrorMessage(null);
    try {
      const res = await runPeekAnalyze(demoDecisionInput);
      setDemoDecisionReport(res);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setDemoDecisionLoading(false);
    }
  }

  /* ========================================================================
     LIVE ACTIONS (With automatic stale-result invalidation on selection change)
     ======================================================================== */
  async function refreshLiveWorkspace() {
    setLiveLoading(true);
    setErrorMessage(null);
    try {
      const ov = await fetchLiveOverview();
      setLiveOverview(ov);
      setLiveSession(ov.session);
      setLiveExperimentData(ov.selected_experiment_data);
      setLiveSyntheticCanaryReport(ov.latest_canary_report);
      setLiveObservationalReport(ov.latest_observational_report);
      setLiveDecisionReport(ov.peek_decision);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setLiveLoading(false);
    }
  }

  async function handleEnterLiveMode() {
    setErrorMessage(null);
    try {
      const current = await fetchLiveSession();
      setLiveSession(current);
      if (current.connected) {
        setScreen("live");
        await refreshLiveWorkspace();
      } else {
        setScreen("live_wizard");
      }
    } catch {
      setScreen("live_wizard");
    }
  }

  async function handleLiveConnect(
    req: LiveConnectRequest,
  ): Promise<LiveSessionStateResponse> {
    const res = await connectLiveFlagsmith(req);
    setLiveSession(res);
    setLiveSyntheticCanaryReport(null);
    setLiveObservationalReport(null);
    setLiveDecisionReport(null);
    return res;
  }

  async function handleLiveSelectResources(
    req: LiveSelectRequest,
  ): Promise<LiveSessionStateResponse> {
    // Clear client-cached reports immediately when underlying selection changes!
    if (
      req.environment_id !== undefined ||
      req.manual_environment_key !== undefined ||
      req.project_id !== undefined
    ) {
      setLiveSyntheticCanaryReport(null);
      setLiveObservationalReport(null);
      setLiveDecisionReport(null);
    } else if (
      req.experiment_id !== undefined ||
      req.metric_id !== undefined ||
      req.treatment_key !== undefined
    ) {
      setLiveObservationalReport(null);
      setLiveDecisionReport(null);
    }

    const res = await selectLiveResources(req);
    setLiveSession(res);
    if (res.selected_experiment_id !== null) {
      try {
        const detail = await fetchLiveExperimentDetail(
          res.selected_experiment_id,
          res.selected_metric_id,
          res.selected_treatment_key,
        );
        setLiveExperimentData(detail);
      } catch {
        setLiveExperimentData(null);
      }
    } else {
      setLiveExperimentData(null);
    }
    return res;
  }

  async function handleFinishLiveWizard() {
    setScreen("live");
    setLivePage("live_overview");
    await refreshLiveWorkspace();
  }

  async function handleSelectLiveExperiment(experimentId: number) {
    setLiveLoading(true);
    setErrorMessage(null);
    setLiveObservationalReport(null);
    setLiveDecisionReport(null);
    try {
      await selectLiveResources({ experiment_id: experimentId });
      await refreshLiveWorkspace();
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setLiveLoading(false);
    }
  }

  async function handleSelectLiveMetric(metricId: number) {
    setLiveLoading(true);
    setErrorMessage(null);
    setLiveObservationalReport(null);
    setLiveDecisionReport(null);
    try {
      await selectLiveResources({ metric_id: metricId });
      await refreshLiveWorkspace();
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setLiveLoading(false);
    }
  }

  async function handleSelectLiveTreatment(treatmentKey: string) {
    setLiveLoading(true);
    setErrorMessage(null);
    setLiveObservationalReport(null);
    setLiveDecisionReport(null);
    try {
      await selectLiveResources({ treatment_key: treatmentKey });
      await refreshLiveWorkspace();
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setLiveLoading(false);
    }
  }

  async function handleInspectRealEvidence() {
    setLiveCanaryLoading(true);
    setErrorMessage(null);
    try {
      const res = await runLiveExperimentEvidenceInspection();
      setLiveObservationalReport(res);
      const ov = await fetchLiveOverview();
      setLiveOverview(ov);
      setLiveSession(ov.session);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setLiveCanaryLoading(false);
    }
  }

  async function handleRunLiveCanary(req: LiveCanaryGuardedRequest) {
    setLiveCanaryLoading(true);
    setErrorMessage(null);
    try {
      const res = await runGuardedLiveCanary(req);
      setLiveSyntheticCanaryReport(res);
      const ov = await fetchLiveOverview();
      setLiveOverview(ov);
      setLiveSession(ov.session);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setLiveCanaryLoading(false);
    }
  }

  async function handleEvaluateLivePeek(req: LivePeekEvaluateRequest) {
    setLiveDecisionLoading(true);
    setErrorMessage(null);
    try {
      const res = await evaluateLivePeekGuard(req);
      setLiveDecisionReport(res);
      const ov = await fetchLiveOverview();
      setLiveOverview(ov);
      setLiveSession(ov.session);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setLiveDecisionLoading(false);
    }
  }

  async function handleEvaluateManualFallback() {
    setLiveDecisionLoading(true);
    setErrorMessage(null);
    try {
      const res = await runPeekAnalyze(liveManualInput);
      setLiveDecisionReport(res);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setLiveDecisionLoading(false);
    }
  }

  async function handleRunLiveSim() {
    setLiveSimLoading(true);
    setErrorMessage(null);
    try {
      const res = await runPeekSimulation(liveSimConfig);
      setLiveSimResult(res);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setLiveSimLoading(false);
    }
  }

  async function handleDisconnectLive() {
    setErrorMessage(null);
    try {
      const cleared = await disconnectLiveSession();
      setLiveSession(cleared);
      setLiveOverview(null);
      setLiveExperimentData(null);
      setLiveSyntheticCanaryReport(null);
      setLiveObservationalReport(null);
      setLiveDecisionReport(null);
      setScreen("entry");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : String(err));
    }
  }

  useEffect(() => {
    // Entry screen loads with zero Flagsmith credentials or network calls.
  }, []);

  const activeLiveProjectName =
    liveSession.projects.find((p) => p.id === liveSession.selected_project_id)
      ?.name ?? null;

  if (screen === "entry") {
    return (
      <WorkspaceEntryPage
        onSelectDemo={handleEnterDemoMode}
        onSelectLive={() => void handleEnterLiveMode()}
        hasActiveLiveSession={liveSession.connected}
        liveApiUrl={liveSession.api_url}
      />
    );
  }

  if (screen === "demo_walkthrough") {
    return (
      <DemoWalkthroughPage
        onComplete={handleCompleteWalkthrough}
        onBackToEntry={() => setScreen("entry")}
      />
    );
  }

  if (screen === "live_wizard") {
    return (
      <LiveConnectWizardPage
        session={liveSession}
        onConnect={handleLiveConnect}
        onSelectResources={handleLiveSelectResources}
        onFinishWizard={() => void handleFinishLiveWizard()}
        onBackToEntry={() => setScreen("entry")}
      />
    );
  }

  if (screen === "demo") {
    return (
      <div className="app-layout">
        <AppSidebar
          workspaceKind="demo"
          activePage={demoPage}
          onNavigateDemo={setDemoPage}
          onSwitchWorkspace={() => setScreen("entry")}
          onReplayWalkthrough={() => setScreen("demo_walkthrough")}
          mobileOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
        />

        <div className="workspace">
          <Topbar
            workspaceKind="demo"
            activePage={demoPage}
            onOpenMobileMenu={() => setMobileMenuOpen(true)}
            onSwitchWorkspace={() => setScreen("entry")}
          />

          <main className="main-content">
            {errorMessage && (
              <ErrorState
                message={errorMessage}
                onDismiss={() => setErrorMessage(null)}
              />
            )}

            {demoPage === "demo_overview" && (
              <DemoOverviewPage
                presets={demoPresets}
                selectedPresetId={demoPresetId}
                onSelectPreset={(p) => void handleSelectDemoPreset(p)}
                verdict={demoVerdict}
                loading={demoVerdictLoading}
                onNavigateDemo={setDemoPage}
              />
            )}

            {demoPage === "demo_canary" && (
              <DemoCanaryPage
                spec={demoCanarySpec}
                onChangeSpec={setDemoCanarySpec}
                onRunCanary={() => void handleRunDemoCanary()}
                report={demoCanaryReport}
                loading={demoCanaryLoading}
              />
            )}

            {demoPage === "demo_peek" && (
              <PeekGuardPage
                simConfig={demoSimConfig}
                onChangeSimConfig={setDemoSimConfig}
                onRunSimulation={() => void handleRunDemoSim()}
                simResult={demoSimResult}
                simLoading={demoSimLoading}
                decisionInput={demoDecisionInput}
                onChangeDecisionInput={setDemoDecisionInput}
                onAnalyzeExperiment={() => void handleAnalyzeDemoDecision()}
                decisionReport={demoDecisionReport}
                decisionLoading={demoDecisionLoading}
              />
            )}

            {demoPage === "demo_ci" && (
              <DemoCiGuidePage
                onOpenLiveWizard={() => void handleEnterLiveMode()}
              />
            )}
          </main>
        </div>
      </div>
    );
  }

  return (
    <div className="app-layout">
      <AppSidebar
        workspaceKind="live"
        activePage={livePage}
        onNavigateLive={setLivePage}
        onSwitchWorkspace={() => setScreen("entry")}
        liveApiUrl={liveSession.api_url}
        liveEnvName={liveSession.selected_environment_name}
        liveConnectionStatus={liveSession.connection_status}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="workspace">
        <Topbar
          workspaceKind="live"
          activePage={livePage}
          liveEnvName={liveSession.selected_environment_name}
          liveStatus={
            liveOverview?.overall_status ?? liveSession.connection_status
          }
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          onSwitchWorkspace={() => setScreen("entry")}
        />

        <main className="main-content">
          {errorMessage && (
            <ErrorState
              message={errorMessage}
              onDismiss={() => setErrorMessage(null)}
            />
          )}

          {livePage === "live_overview" && (
            <LiveOverviewPage
              session={liveSession}
              overview={liveOverview}
              loading={liveLoading}
              onRefresh={() => void refreshLiveWorkspace()}
              onNavigateLive={setLivePage}
            />
          )}

          {livePage === "live_experiments" && (
            <LiveExperimentsPage
              projectName={activeLiveProjectName}
              environmentName={liveSession.selected_environment_name}
              experiments={liveSession.experiments}
              selectedExperimentId={liveSession.selected_experiment_id}
              experimentData={liveExperimentData}
              loading={liveLoading}
              onSelectExperiment={(id) => void handleSelectLiveExperiment(id)}
              onSelectMetric={(mid) => void handleSelectLiveMetric(mid)}
              onSelectTreatment={(tKey) => void handleSelectLiveTreatment(tKey)}
              onRefreshExperiment={() => void refreshLiveWorkspace()}
              onNavigateLive={setLivePage}
            />
          )}

          {livePage === "live_canary" && (
            <LiveCanaryPage
              session={liveSession}
              experimentData={liveExperimentData}
              spec={liveCanarySpec}
              onChangeSpec={setLiveCanarySpec}
              syntheticReport={liveSyntheticCanaryReport}
              observationalReport={liveObservationalReport}
              loading={liveCanaryLoading}
              onInspectRealEvidence={() => void handleInspectRealEvidence()}
              onRunLiveCanary={(req) => void handleRunLiveCanary(req)}
              onNavigateLive={setLivePage}
            />
          )}

          {livePage === "live_peek" && (
            <LivePeekGuardPage
              projectName={activeLiveProjectName}
              environmentName={liveSession.selected_environment_name}
              experimentData={liveExperimentData}
              onSelectMetric={(mid) => void handleSelectLiveMetric(mid)}
              onEvaluateLivePeek={(req) => void handleEvaluateLivePeek(req)}
              manualInput={liveManualInput}
              onChangeManualInput={setLiveManualInput}
              onEvaluateManualFallback={() =>
                void handleEvaluateManualFallback()
              }
              decisionReport={liveDecisionReport}
              decisionLoading={liveDecisionLoading}
              simConfig={liveSimConfig}
              onChangeSimConfig={setLiveSimConfig}
              onRunSimulation={() => void handleRunLiveSim()}
              simResult={liveSimResult}
              simLoading={liveSimLoading}
              onNavigateLive={setLivePage}
            />
          )}

          {livePage === "live_ci" && (
            <LiveCiPage
              session={liveSession}
              experimentData={liveExperimentData}
            />
          )}

          {livePage === "live_settings" && (
            <LiveSettingsPage
              session={liveSession}
              onSelectResources={async (req) => {
                const updated = await handleLiveSelectResources(req);
                await refreshLiveWorkspace();
                return updated;
              }}
              onOpenWizard={() => setScreen("live_wizard")}
              onDisconnect={() => void handleDisconnectLive()}
            />
          )}
        </main>
      </div>
    </div>
  );
}
