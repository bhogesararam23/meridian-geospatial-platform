/**
 * API version negotiation helpers (mirror Python meridian_client.api_version).
 * Does not invent endpoints or enable unreleased APIs.
 */

export const SUPPORTED_MAJORS = [1] as const;
export const DEFAULT_MAJOR = 1;

export function acceptHeaders(
  major: number = DEFAULT_MAJOR,
  media: string = "application/json",
): Record<string, string> {
  if (!(SUPPORTED_MAJORS as readonly number[]).includes(major)) {
    throw new Error(
      `unsupported API major ${major}; supported=${SUPPORTED_MAJORS.join(",")}`,
    );
  }
  return {
    Accept: media,
    "Accept-Version": String(major),
    "X-Meridian-Client-Version": `typescript-sdk/${major}`,
  };
}

export function parseServerVersions(
  capabilities: Record<string, unknown>,
): {
  ok: boolean;
  supportedMajors: number[];
  serverVersion?: unknown;
  reason?: string;
  note?: string;
} {
  if (!capabilities || typeof capabilities !== "object") {
    return { ok: false, supportedMajors: [], reason: "capabilities must be an object" };
  }
  const raw = (capabilities.api_versions ?? capabilities.versions) as unknown;
  const majors: number[] = [];
  if (Array.isArray(raw)) {
    for (const item of raw) {
      const n = Number(item);
      if (Number.isFinite(n)) majors.push(Math.trunc(n));
    }
  } else if (capabilities.version != null) {
    const head = String(capabilities.version).split(".", 1)[0];
    const n = Number(head);
    if (Number.isFinite(n)) majors.push(Math.trunc(n));
  }
  return {
    ok: true,
    supportedMajors: [...new Set(majors)].sort((a, b) => a - b),
    serverVersion: capabilities.version,
    note: "Parsed from caller-supplied capabilities — does not probe the network.",
  };
}

export function negotiate(opts: {
  clientMajor?: number;
  capabilities?: Record<string, unknown> | null;
} = {}): {
  ok: boolean;
  agreedMajor: number | null;
  serverKnown?: boolean;
  serverMajors?: number[];
  headers?: Record<string, string>;
  reason?: string;
  note?: string;
} {
  const clientMajor = opts.clientMajor ?? DEFAULT_MAJOR;
  if (!(SUPPORTED_MAJORS as readonly number[]).includes(clientMajor)) {
    return {
      ok: false,
      agreedMajor: null,
      reason: `client major ${clientMajor} not in SDK support set`,
    };
  }
  if (opts.capabilities == null) {
    return {
      ok: true,
      agreedMajor: clientMajor,
      serverKnown: false,
      headers: acceptHeaders(clientMajor),
      note: "No capabilities doc — client preference only.",
    };
  }
  const parsed = parseServerVersions(opts.capabilities);
  const server = new Set(parsed.supportedMajors);
  if (server.size > 0 && !server.has(clientMajor)) {
    return {
      ok: false,
      agreedMajor: null,
      serverKnown: true,
      serverMajors: [...server].sort((a, b) => a - b),
      reason: `client major ${clientMajor} not in server majors`,
    };
  }
  return {
    ok: true,
    agreedMajor: clientMajor,
    serverKnown: server.size > 0,
    serverMajors: [...server].sort((a, b) => a - b),
    headers: acceptHeaders(clientMajor),
    note: "Negotiation over caller-supplied capabilities only",
  };
}
