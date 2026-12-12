import { ArrowLeft, Radio } from "lucide-react";
import { useCallback, useEffect, useReducer, useState } from "react";
import { Link } from "react-router-dom";
import { DriftCharts } from "../components/app/DriftCharts";
import { EventLog } from "../components/app/EventLog";
import { RegistryPanel } from "../components/app/RegistryPanel";
import { SimulatorPanel } from "../components/app/SimulatorPanel";
import { StatusBanner } from "../components/app/StatusBanner";
import { LogoMark } from "../components/ui/Logo";
import { AdminKeyButton } from "../components/ui/AdminKey";
import { ThemeToggle } from "../components/ui/ThemeToggle";
import { api, STATUS_POLL_MS, type HealthStatus, type ModelsResponse, type PipelineEvent } from "../lib/api";
import { eventsReducer } from "../lib/store";
import { useSSE } from "../lib/useSSE";

export default function MissionControl() {
  const [status, setStatus] = useState<HealthStatus | null>(null);
  const [models, setModels] = useState<ModelsResponse | null>(null);
  const [driftKey, setDriftKey] = useState(0);
  const [events, dispatch] = useReducer(eventsReducer, []);

  const loadStatus = useCallback(() => {
    api.status().then(setStatus).catch(() => undefined);
  }, []);
  const loadModels = useCallback(() => {
    api.models().then(setModels).catch(() => undefined);
  }, []);

  useEffect(() => {
    loadStatus();
    loadModels();
    const id = setInterval(loadStatus, STATUS_POLL_MS);
    return () => clearInterval(id);
  }, [loadStatus, loadModels]);

  const onEvent = useCallback(
    (e: PipelineEvent) => {
      dispatch({ type: "add", event: e });
      loadStatus();
      if (e.tag === "GATE" || e.tag === "SERVE") loadModels();
      if (e.type === "window_evaluated") setDriftKey((k) => k + 1);
    },
    [loadStatus, loadModels],
  );
  const { connected } = useSSE(api.eventsUrl(), onEvent);

  return (
    <div className="min-h-screen">
      <div className="grid-bg pointer-events-none fixed inset-0 opacity-60 [mask-image:linear-gradient(to_bottom,black,transparent_70%)]" />
      <header className="sticky top-0 z-40 border-b border-line/60 bg-bg/75 backdrop-blur-xl">
        <div className="mx-auto flex h-14 max-w-[1500px] items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Link to="/" data-testid="nav-home" className="flex items-center gap-2 rounded-lg px-1 text-muted transition hover:text-ink" aria-label="Back to overview">
              <ArrowLeft size={16} />
              <LogoMark className="h-7 w-7" />
            </Link>
            <div className="leading-tight">
              <div className="text-sm font-bold tracking-tight">Mission Control</div>
              <div className="hidden font-mono text-[10px] text-muted sm:block">DriftGuard · continuous training</div>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className={`chip ${connected ? "border-healthy/40 text-healthy" : "border-line text-muted"}`} title="Server-Sent Events connection">
              <Radio size={12} className={connected ? "animate-pulse" : ""} /> {connected ? "live" : "connecting"}
            </span>
            <AdminKeyButton />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="relative mx-auto max-w-[1500px] space-y-5 px-4 py-6 sm:px-6">
        <StatusBanner status={status} />
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="lg:col-span-4 xl:col-span-3">
            <SimulatorPanel onSimulated={loadStatus} />
          </div>
          <div className="lg:col-span-8 xl:col-span-9">
            <DriftCharts refreshKey={driftKey} />
          </div>
          <div className="lg:col-span-7">
            <RegistryPanel data={models} onChanged={() => (loadModels(), loadStatus())} />
          </div>
          <div className="lg:col-span-5">
            <EventLog events={events} />
          </div>
        </div>
      </main>
    </div>
  );
}
