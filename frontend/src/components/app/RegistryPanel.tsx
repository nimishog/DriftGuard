import { motion } from "framer-motion";
import { Database, RotateCcw, Swords } from "lucide-react";
import { useState } from "react";
import { api, type ModelRow, type ModelsResponse } from "../../lib/api";
import { fmt } from "../../lib/format";

const statusClass: Record<ModelRow["status"], string> = {
  Active: "text-healthy border-healthy/40 bg-healthy/10",
  Archived: "text-muted border-line bg-bg/40",
  Rejected: "text-danger border-danger/40 bg-danger/10",
};

function ScoreBar({ label, value, tone }: { label: string; value: number | null; tone: string }) {
  return (
    <div>
      <div className="flex items-baseline justify-between">
        <span className="text-xs text-muted">{label}</span>
        <span className="font-mono text-2xl font-bold tabular-nums" style={{ color: `rgb(var(--${tone}))` }}>
          {fmt(value)}
        </span>
      </div>
      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-line/70">
        <motion.div
          className="h-full rounded-full"
          style={{ background: `rgb(var(--${tone}))` }}
          initial={{ width: 0 }}
          animate={{ width: `${(value ?? 0) * 100}%` }}
          transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }}
        />
      </div>
    </div>
  );
}

export function RegistryPanel({ data, onChanged }: { data: ModelsResponse | null; onChanged?: () => void }) {
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const latest = data?.latest_run ?? null;
  const delta = latest && latest.champion_score !== null && latest.challenger_score !== null ? latest.challenger_score - latest.champion_score : null;

  async function rollback(version: string) {
    setPending(version);
    setError(null);
    try {
      await api.rollback(version);
      onChanged?.();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPending(null);
    }
  }

  return (
    <section data-testid="registry-panel" className="panel flex h-full flex-col p-5">
      <h2 className="panel-title">
        <Database size={14} /> Champion vs Challenger &amp; Registry
      </h2>

      <div data-testid="champion-challenger" className="mt-4 rounded-xl border border-line/70 bg-bg/30 p-4">
        <div className="mb-3 flex items-center justify-between text-xs">
          <span className="flex items-center gap-1.5 font-medium text-muted">
            <Swords size={13} /> Latest run {latest ? <b className="font-mono text-ink">{latest.version}</b> : null}
          </span>
          {latest && <span className={`chip ${statusClass[latest.status]}`}>{latest.status === "Rejected" ? "Gate: rejected" : latest.champion_score === null ? "Bootstrap" : "Gate: promoted"}</span>}
        </div>
        {latest ? (
          <div className="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
            <ScoreBar label="Champion F1 (holdout)" value={latest.champion_score} tone="muted" />
            <ScoreBar label="Challenger F1 (holdout)" value={latest.challenger_score} tone={latest.status === "Rejected" ? "danger" : "healthy"} />
            <div className="text-right font-mono text-sm">
              <div className="text-[11px] text-muted">ΔF1</div>
              <div className={delta === null ? "text-muted" : delta > 0 ? "text-healthy" : "text-danger"}>{delta === null ? "—" : `${delta > 0 ? "+" : ""}${delta.toFixed(3)}`}</div>
            </div>
          </div>
        ) : (
          <p className="text-sm text-muted">No training runs yet.</p>
        )}
      </div>

      <div className="scroll-thin mt-4 flex-1 overflow-x-auto">
        <table data-testid="registry-table" className="w-full min-w-[520px] text-sm">
          <thead>
            <tr className="border-b border-line/70 text-left text-[11px] uppercase tracking-wider text-muted">
              <th className="py-2 pr-3 font-medium">Version</th>
              <th className="py-2 pr-3 font-medium">Trigger cause</th>
              <th className="py-2 pr-3 text-right font-medium">Champ F1</th>
              <th className="py-2 pr-3 text-right font-medium">Score</th>
              <th className="py-2 pr-3 font-medium">Status</th>
              <th className="py-2 text-right font-medium" aria-label="Actions" />
            </tr>
          </thead>
          <tbody>
            {(data?.models ?? []).map((m) => (
              <tr key={m.version} className={`border-b border-line/40 last:border-0 ${m.is_active ? "bg-accent/5" : ""}`}>
                <td className="py-2.5 pr-3 font-mono font-semibold">{m.version}</td>
                <td className="max-w-[180px] truncate py-2.5 pr-3 font-mono text-xs text-muted" title={m.trigger_cause}>
                  {m.trigger_cause}
                </td>
                <td className="py-2.5 pr-3 text-right font-mono tabular-nums text-muted">{fmt(m.champion_score)}</td>
                <td className="py-2.5 pr-3 text-right font-mono tabular-nums">{fmt(m.challenger_score)}</td>
                <td className="py-2.5 pr-3">
                  <span className={`chip ${statusClass[m.status]}`}>{m.status}</span>
                </td>
                <td className="py-2.5 text-right">
                  <button
                    data-testid={`rollback-${m.version}`}
                    disabled={m.is_active || m.status === "Rejected" || pending !== null}
                    onClick={() => rollback(m.version)}
                    className="inline-flex items-center gap-1 rounded-lg border border-line px-2.5 py-1 text-xs font-medium text-muted transition hover:border-swap/60 hover:text-swap disabled:cursor-not-allowed disabled:opacity-30"
                  >
                    <RotateCcw size={12} className={pending === m.version ? "animate-spin" : ""} /> Rollback
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {error && <p className="mt-2 text-xs text-danger">{error}</p>}
    </section>
  );
}
