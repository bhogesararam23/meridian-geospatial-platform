/**
 * Client-side rate-limit budget helpers (mirror developer.rate_limit_plan).
 * Does not raise gateway MERIDIAN_RATELIMIT_RESERVE (default stays 1).
 */

export interface ClientBudget {
  id: string;
  suggestedRps: number;
  burst: number;
  on429: string;
  note: string;
}

const DEFAULTS: ClientBudget[] = [
  {
    id: "search",
    suggestedRps: 5,
    burst: 10,
    on429: "backoff_retry_honor_retry_after",
    note: "Autocomplete + /v1/search combined client budget",
  },
  {
    id: "route",
    suggestedRps: 2,
    burst: 4,
    on429: "backoff_retry_honor_retry_after",
    note: "Route / map-match client budget",
  },
  {
    id: "tile",
    suggestedRps: 20,
    burst: 40,
    on429: "backoff_retry_honor_retry_after",
    note: "Tile fetch budget — still respect 429",
  },
];

export function inventoryClientBudgets(): {
  ok: boolean;
  budgets: ClientBudget[];
  gatewayReserveDefault: number;
  productionReserveMutable: boolean;
  note: string;
} {
  return {
    ok: true,
    budgets: DEFAULTS.map((b) => ({ ...b })),
    gatewayReserveDefault: 1,
    productionReserveMutable: false,
    note:
      "Client budget hints only — does not change MERIDIAN_RATELIMIT_RESERVE.",
  };
}

export function planSdkRateLimits(opts?: {
  endpoints?: string[];
  multiply?: number;
}): {
  ok: boolean;
  endpointCount: number;
  endpoints: ClientBudget[];
  multiply: number;
  gatewayReserveDefault: number;
  executed: boolean;
  note: string;
} {
  const multiply = opts?.multiply ?? 1;
  if (!(multiply > 0)) {
    throw new Error("multiply must be positive");
  }
  const wanted = new Set(
    (opts?.endpoints ?? []).map((e) => String(e).trim()).filter(Boolean),
  );
  const endpoints = DEFAULTS.filter(
    (b) => wanted.size === 0 || wanted.has(b.id),
  ).map((b) => ({
    ...b,
    suggestedRps: b.suggestedRps * multiply,
    burst: Math.max(1, Math.round(b.burst * multiply)),
  }));
  return {
    ok: true,
    endpointCount: endpoints.length,
    endpoints,
    multiply,
    gatewayReserveDefault: 1,
    executed: false,
    note:
      "SDK rate-limit plan only — does not configure gateway quotas.",
  };
}
