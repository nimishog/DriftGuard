import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { API_URL } from "../lib/api";
import * as fx from "./fixtures";

export const handlers = [
  http.get(`${API_URL}/health/status`, () => HttpResponse.json(fx.status())),
  http.get(`${API_URL}/metrics/drift`, ({ request }) =>
    HttpResponse.json(fx.drift(new URL(request.url).searchParams.get("feature") ?? "amount")),
  ),
  http.get(`${API_URL}/models`, () => HttpResponse.json(fx.models())),
];

export const server = setupServer(...handlers);
export { http, HttpResponse };
