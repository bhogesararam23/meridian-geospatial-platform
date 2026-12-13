/**
 * Client authentication helpers (mirror Python meridian_client.auth).
 * Does not mint API keys or claim a hosted IdP.
 */

export function bearerHeader(apiKey: string): Record<string, string> {
  const key = String(apiKey ?? "").trim();
  if (!key) {
    throw new Error("apiKey required");
  }
  return { Authorization: `Bearer ${key}` };
}

export function authModeInventory(): {
  ok: boolean;
  preferred: string;
  modes: Array<Record<string, string>>;
  credentialsInvented: boolean;
  note: string;
} {
  return {
    ok: true,
    preferred: "api_key_header",
    modes: [
      { id: "api_key_header", header: "Authorization", scheme: "Bearer" },
      { id: "local_fixture", note: "offline fixtures — no credentials" },
    ],
    credentialsInvented: false,
    note: "SDK auth inventory only — keys must be provisioned out-of-band.",
  };
}

export function applyAuthHeaders(
  headers: Record<string, string> | undefined,
  apiKey?: string | null,
): Record<string, string> {
  const out: Record<string, string> = { ...(headers ?? {}) };
  if (apiKey != null && String(apiKey).trim()) {
    Object.assign(out, bearerHeader(apiKey));
  }
  return out;
}
