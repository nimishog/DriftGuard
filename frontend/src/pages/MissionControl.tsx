import gsap from "gsap";
import { Radio, AudioLines, Layers3, ListTree, SlidersHorizontal } from "lucide-react";
import { useCallback, useEffect, useReducer, useState } from "react";
import { Link } from "react-router-dom";
import { DriftCharts } from "../components/app/DriftCharts";
import { EventLog } from "../components/app/EventLog";
import { RegistryPanel } from "../components/app/RegistryPanel";
import { SimulatorPanel } from "../components/app/SimulatorPanel";
import { StatusBanner } from "../components/app/StatusBanner";
import { Logo } from "../components/ui/Logo";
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
    api
      .status()
      .then(setStatus)
      .catch(() => undefined);
  }, []);
  const loadModels = useCallback(() => {
    api
      .models()
      .then(setModels)
      .catch(() => undefined);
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

  const [focus, setFocus] = useState("monitor");
  useEffect(() => {
    const mm = gsap.matchMedia();
    mm.add("(prefers-reduced-motion: no-preference)", () => {
      gsap.from(".desk > *", {
        opacity: 0,
        y: 14,
        stagger: 0.065,
        duration: 0.48,
        ease: "power2.out",
        clearProps: "opacity,transform",
      });
    });
    const update = () => {
      const selected = location.hash.slice(1);
      const visible = (id: string) => {
        const rect = document.getElementById(id)?.getBoundingClientRect();
        return rect && rect.top < innerHeight - 80 && rect.bottom > 120;
      };
      if (scrollY < 5 && !selected) return setFocus("monitor");
      if (selected && selected !== "monitor" && visible(selected)) return setFocus(selected);
      const target = ["events", "registry", "simulate"].find(
        (id) => visible(id) && document.getElementById(id)!.getBoundingClientRect().top < innerHeight * 0.42,
      );
      setFocus(target ?? "monitor");
    };
    window.addEventListener("hashchange", update);
    window.addEventListener("scroll", update, { passive: true });
    return () => {
      mm.revert();
      window.removeEventListener("hashchange", update);
      window.removeEventListener("scroll", update);
    };
  }, []);
  const items = [
    ["monitor", "Monitor", AudioLines],
    ["simulate", "Simulate", SlidersHorizontal],
    ["registry", "Registry", Layers3],
    ["events", "Events", ListTree],
  ] as const;
  return (
    <div className="console min-h-screen" id="monitor">
      <header>
        <div className="bar shell">
          <Link to="/" data-testid="nav-home" aria-label="Back to overview">
            <Logo />
          </Link>
          <nav aria-label="Dashboard">
            {items.map(([id, title, Icon]) => (
              <a
                key={id}
                href={"#" + id}
                aria-current={focus === id ? "location" : undefined}
                onClick={() => setFocus(id)}
              >
                <Icon size={16} />
                {title}
              </a>
            ))}
          </nav>
          <div className="tools">
            <span className={connected ? "online" : ""} title="Server-Sent Events connection">
              <Radio size={16} className={connected ? "animate-pulse" : ""} />
              {connected ? (import.meta.env.VITE_API_URL === "/demo" ? "Local demo" : "Connected") : "Connecting"}
            </span>
            {import.meta.env.VITE_API_URL !== "/demo" && <AdminKeyButton />}
            <ThemeToggle />
          </div>
        </div>
      </header>
      <main>
        <StatusBanner status={status} />
        <div className="desk shell">
          <DriftCharts refreshKey={driftKey} />
          <div id="simulate">
            <SimulatorPanel status={status} onSimulated={loadStatus} />
          </div>
          <div id="registry">
            <RegistryPanel
              data={models}
              onChanged={() => {
                loadModels();
                loadStatus();
              }}
            />
          </div>
          <div id="events">
            <EventLog events={events} />
          </div>
        </div>
      </main>
    </div>
  );
}
