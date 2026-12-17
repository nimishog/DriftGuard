// Capacity sweep for the hot path: constant-arrival steps of increasing RPS against POST /predict
// on ONE uvicorn worker. Each step is tagged so the summary reports per-step latency, errors and
// dropped iterations (requests k6 could not start because the server fell behind).
//
//   k6 run --summary-export bench/results/capacity_summary.json bench/capacity.js
//
// Capacity = the highest step with 0 failed requests, 0 dropped iterations and p99 < 10 ms.
// Note: k6 runs on the same machine as the stack, so the client competes for CPU.
import http from "k6/http";

const API = __ENV.API_URL || "http://localhost:8000";
const STEPS = (__ENV.STEPS || "400,500,600,700,800,1200").split(",").map(Number);
const STEP_S = Number(__ENV.STEP_SECONDS || 20);
const GAP_S = 5;

const scenarios = {};
const thresholds = {};
STEPS.forEach((rps, i) => {
  scenarios[`rps_${rps}`] = {
    executor: "constant-arrival-rate",
    exec: "predict",
    rate: rps,
    timeUnit: "1s",
    duration: `${STEP_S}s`,
    startTime: `${i * (STEP_S + GAP_S)}s`,
    preAllocatedVUs: Math.max(20, Math.ceil(rps / 50)),
    maxVUs: Math.max(100, Math.ceil(rps / 5)),
    tags: { step: String(rps) },
  };
  // permissive thresholds: only there so the summary export contains per-step sub-metrics
  thresholds[`http_req_duration{step:${rps}}`] = ["p(99)>=0"];
  thresholds[`http_req_failed{step:${rps}}`] = ["rate>=0"];
  thresholds[`http_reqs{step:${rps}}`] = ["count>=0"];
  thresholds[`dropped_iterations{step:${rps}}`] = ["count>=0"];
});

export const options = {
  discardResponseBodies: true,
  summaryTrendStats: ["avg", "med", "p(95)", "p(99)", "max"],
  scenarios,
  thresholds,
};

const CHANNELS = [...Array(8).fill("web"), ...Array(7).fill("mobile"), ...Array(4).fill("pos"), "atm"];
const gauss = (mu, sd) => mu + sd * Math.sqrt(-2 * Math.log(1 - Math.random())) * Math.cos(2 * Math.PI * Math.random());
const HEADERS = { headers: { "Content-Type": "application/json" } };

export function predict() {
  http.post(
    `${API}/predict`,
    JSON.stringify({
      amount: gauss(100, 30), tenure: gauss(36, 12), velocity: gauss(5, 2), balance: gauss(2000, 600),
      channel: CHANNELS[Math.floor(Math.random() * CHANNELS.length)],
      hour: ((Math.round(gauss(14, 4)) % 24) + 24) % 24,
    }),
    HEADERS,
  );
}
