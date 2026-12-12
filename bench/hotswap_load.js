// DriftGuard zero-downtime hot-swap benchmark.
//
// Sustains a constant arrival rate against POST /predict for 90 s. At t=20 s a second
// scenario injects a severe-drift batch through POST /simulate/batch, which drives the full
// control-plane loop (drift -> lock -> DooD trainer -> gate -> promote -> /internal/reload)
// while the load is running. Asserts zero failed requests across the swap and records how
// many requests each model version served.
//
//   k6 run --summary-export bench/results/k6_summary.json bench/hotswap_load.js
//   API_URL=http://serving-api:8000 RPS=400 k6 run bench/hotswap_load.js
import http from "k6/http";
import { check } from "k6";
import { Counter, Gauge } from "k6/metrics";

const API = __ENV.API_URL || "http://localhost:8000";
const RPS = Number(__ENV.RPS || 400);
const DURATION = __ENV.DURATION || "90s";
const HEADERS = { headers: { "Content-Type": "application/json" } };
const ADMIN = { headers: { "Content-Type": "application/json", "X-DriftGuard-Key": __ENV.ADMIN_KEY || "" } };

export const options = {
  discardResponseBodies: false,
  summaryTrendStats: ["avg", "min", "med", "p(90)", "p(95)", "p(99)", "max"],
  scenarios: {
    load: {
      executor: "constant-arrival-rate",
      exec: "predict",
      rate: RPS,
      timeUnit: "1s",
      duration: DURATION,
      preAllocatedVUs: 80,
      maxVUs: 400,
    },
    drift: {
      executor: "shared-iterations",
      exec: "injectDrift",
      vus: 1,
      iterations: 1,
      startTime: "20s",
      maxDuration: "30s",
    },
  },
  thresholds: {
    http_req_failed: ["rate==0"],
    http_req_duration: ["p(99)<250"],
    checks: ["rate==1"],
  },
};

const servedV1 = new Counter("served_by_v1");
const servedV2 = new Counter("served_by_v2");
const servedOther = new Counter("served_by_other");
const firstV2At = new Gauge("first_v2_seen_ms_since_start");
const T0 = Date.now();
let sawV2 = false;

// Must match the oracle's baseline mix (web .40, mobile .35, pos .20, atm .05); otherwise the
// load itself is (correctly) flagged as covariate drift and consumes the retrain cooldown.
const CHANNELS = [...Array(8).fill("web"), ...Array(7).fill("mobile"), ...Array(4).fill("pos"), "atm"];
const gauss = (mu, sd) => mu + sd * Math.sqrt(-2 * Math.log(1 - Math.random())) * Math.cos(2 * Math.PI * Math.random());

function payload() {
  return JSON.stringify({
    amount: gauss(100, 30),
    tenure: gauss(36, 12),
    velocity: gauss(5, 2),
    balance: gauss(2000, 600),
    channel: CHANNELS[Math.floor(Math.random() * CHANNELS.length)],
    hour: ((Math.round(gauss(14, 4)) % 24) + 24) % 24,
  });
}

export function predict() {
  const res = http.post(`${API}/predict`, payload(), HEADERS);
  const ok = check(res, { "status is 200": (r) => r.status === 200 });
  if (!ok) return;
  const v = res.json("model_version");
  if (v === "v1") servedV1.add(1);
  else if (v === "v2") {
    servedV2.add(1);
    if (!sawV2) {
      sawV2 = true;
      firstV2At.add(Date.now() - T0);
    }
  } else servedOther.add(1);
}

export function injectDrift() {
  const res = http.post(`${API}/simulate/batch`, JSON.stringify({ mode: "severe", n: 400, seed: 7 }), ADMIN);
  check(res, { "drift injected (202)": (r) => r.status === 202 });
}
