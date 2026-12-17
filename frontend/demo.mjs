import { spawn } from "node:child_process";
// Loopback-only preview. State, metrics and prediction scores are synthetic.
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname } from "node:path";
const clients = new Set(),
  now = () => Date.now() / 1000;
let state = "Healthy",
  active = "v2",
  count = 4800,
  shift = 0,
  sequence = 0;
const rows = ["v1", "v2"].map((version, i) => ({
  version,
  created_at: now() - 900 + i * 720,
  trigger_cause: i ? "drift:amount" : "bootstrap",
  champion_score: i ? 0.71 : null,
  challenger_score: i ? 0.93 : 0.89,
}));
const history = Array.from({ length: 48 }, (_, i) => ({ ts: now() - (48 - i) * 10, shift: i === 32 ? 1 : 0 }));
function send(tag, type, message) {
  const id = ++sequence;
  const frame =
    "event: pipeline\nid: " +
    id +
    "\ndata: " +
    JSON.stringify({ ts: now(), id: String(id), tag, type, message, payload: {} }) +
    "\n\n";
  for (const res of clients) res.write(frame);
}
function windowEvent() {
  history.push({ ts: now(), shift });
  if (history.length > 48) history.shift();
  send(
    "DRIFT",
    "window_evaluated",
    shift ? "Distribution shifted on amount" : "Reference and live distributions aligned",
  );
}
function simulate(batch) {
  count += batch.n;
  send("STREAM", "batch", "Received " + batch.n + " simulated predictions");
  shift = batch.mode === "normal" ? 0 : Math.abs(batch.mean_shift) + Math.abs(batch.var_scale - 1);
  if (shift < 0.35) {
    shift = 0;
    windowEvent();
    return;
  }
  state = "Drift Detected";
  windowEvent();
  setTimeout(() => {
    state = "Retraining";
    send("DOCKER", "training", "Training challenger in isolation");
  }, 1500);
  setTimeout(() => {
    state = "Hot-Swapping";
    send("GATE", "promote", "Challenger passed the holdout test");
  }, 4100);
  setTimeout(() => {
    active = "v" + (rows.length + 1);
    rows.push({
      version: active,
      created_at: now(),
      trigger_cause: "drift:amount",
      champion_score: 0.68,
      challenger_score: 0.93,
    });
    shift = 0;
    state = "Healthy";
    send("SERVE", "hot_swap", "Now serving " + active);
    windowEvent();
  }, 5500);
}
function metrics(feature) {
  const features = ["amount", "tenure", "velocity", "balance", "channel", "hour"];
  const psi = ["channel", "hour"].includes(feature),
    method = psi ? "psi" : "ks",
    threshold = psi ? 0.25 : 0.05;
  const bins =
    feature === "tenure"
      ? ["6", "12", "18", "24", "30", "36", "42"]
      : feature === "velocity"
        ? ["1", "2", "3", "4", "5", "6", "7"]
        : feature === "balance"
          ? ["0", "500", "1000", "1500", "2000", "2500", "3000"]
          : feature === "channel"
            ? ["web", "mobile", "pos", "atm"]
            : feature === "hour"
              ? ["0–5", "6–11", "12–17", "18–23"]
              : ["40", "60", "80", "100", "120", "140", "160"];
  const weights = (k) => {
    const a = bins.map((_, i) =>
      Math.exp(-0.5 * ((i - (bins.length - 1) / 2 - k) / (1.12 + features.indexOf(feature) * 0.09)) ** 2),
    );
    return a.map((x) => x / a.reduce((s, v) => s + v));
  };
  const histogram = {
    bins,
    ref: weights(0),
    live: weights(shift ? Math.min(3, shift) : 0.15 * Math.cos(features.indexOf(feature) * 2)),
  };
  const trend = history.map(({ ts, shift }, i) => ({
    ts,
    window_id: String(i),
    breached: !!shift,
    value: shift
      ? psi
        ? 0.47
        : 0.0001
      : (0.08 +
          0.83 *
            (0.5 + 0.26 * Math.sin(ts * 0.197 + features.indexOf(feature)) + 0.24 * Math.cos(ts * 0.071)) ** 1.5) *
        (psi ? 0.105 : 1),
  }));
  const { value, breached } = trend.at(-1);
  return {
    features,
    feature,
    threshold,
    method,
    histogram,
    trend,
    latest: {
      feature,
      threshold,
      method,
      histogram,
      statistic: psi ? value : breached ? 0.42 : 0.04,
      p_value: psi ? null : value,
      psi: psi ? value : null,
      breached,
      severity: breached ? "alert" : "ok",
    },
  };
}
const types = {
  ".html": "text/html",
  ".css": "text/css",
  ".js": "text/javascript",
  ".svg": "image/svg+xml",
  ".woff": "font/woff",
  ".woff2": "font/woff2",
};
createServer(async (req, res) => {
  try {
    if (!["127.0.0.1:5175", "localhost:5175"].includes(req.headers.host)) {
      res.writeHead(403);
      return res.end();
    }
    const url = new URL(req.url, "http://127.0.0.1"),
      path = url.pathname;
    if (!path.startsWith("/demo/")) {
      const file = /^\/(assets|stack)\/[\w.-]+$|^\/favicon\.svg$/.test(path) ? path : "/index.html";
      const bytes = await readFile(new URL("./demo-dist" + file, import.meta.url));
      res.setHeader("Content-Type", types[extname(file)]);
      return res.end(bytes);
    }
    if (path === "/demo/events/stream") {
      res.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-cache" });
      clients.add(res);
      res.on("close", () => clients.delete(res));
      send("STREAM", "connected", "Local simulation connected");
      return;
    }
    let data = "";
    for await (const chunk of req) {
      data += chunk;
      if (data.length > 8192) throw Error();
    }
    const body = JSON.parse(data || "{}");
    res.setHeader("Content-Type", "application/json");
    const reply = (x) => res.end(JSON.stringify(x));
    const models = rows.map((r) => ({
      ...r,
      is_active: r.version === active,
      status: r.version === active ? "Active" : "Archived",
    }));
    switch (path.slice(5)) {
      case "/health/status":
        return reply({
          status: "ok",
          model_version: active,
          pipeline_state: state,
          validation_score: rows.find((r) => r.version === active).challenger_score,
          live_metrics: { accuracy: shift ? 0.64 : 0.946, f1: shift ? 0.68 : 0.93, n: count },
          latency_ms: { p50: 1.1, p95: 1.82, p99: 3.1, count },
          lock: { held: !!shift, holder: null, ttl: null },
          cooldown_remaining: 0,
          redis: "up",
        });
      case "/metrics/drift":
        return reply(metrics(url.searchParams.get("feature") || "amount"));
      case "/models":
        return reply({ models, active_version: active, latest_run: models.at(-1) });
      case "/predict": {
        const probability = 1 / (1 + Math.exp(2 - body.amount / 100 - body.velocity / 10 + body.balance / 5000));
        count++;
        send("SERVE", "prediction", "Sample scored by " + active);
        return reply({
          prediction: Number(probability > 0.5),
          probability,
          model_version: active,
          latency_ms: 1.2,
          request_id: String(count),
        });
      }
      case "/simulate/batch":
      case "/internal/rollback": {
        if (req.method !== "POST" || state !== "Healthy") {
          res.statusCode = 409;
          return reply({ detail: "Wait for the current cycle to finish." });
        }
        if (path.endsWith("batch")) {
          const batch = {
            mean_shift: body.mode === "severe" ? 1.5 : 0.6,
            var_scale: 1,
            regime: body.mode === "severe" ? "f2" : "f1",
            ...body,
            job_id: String(count),
          };
          if (batch.mode === "normal") batch.mean_shift = 0;
          simulate(batch);
          return reply(batch);
        }
        if (!rows.some((r) => r.version === body.version)) throw Error();
        const previous_version = active;
        active = body.version;
        send("SERVE", "rollback", "Restored " + active);
        return reply({ previous_version, version: active, duration_ms: 1.3 });
      }
      default:
        throw Error();
    }
  } catch {
    res.writeHead(400);
    res.end();
  }
}).listen(5175, "127.0.0.1", () => {
  const url = "http://127.0.0.1:5175/#architecture";
  console.log("DriftGuard demo   " + url + "   Ctrl+C to stop");
  if (process.platform === "win32" && process.argv.includes("--open")) {
    spawn("cmd.exe", ["/c", "start", "", url], { windowsHide: true }).on("error", () =>
      console.log("Open " + url),
    );
  }
});
