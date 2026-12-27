/**
 * MeridianClient — typed TypeScript client for the Meridian public API
 * gateway (GEO-0010 / M8). Works in Node 18+ and browsers via the
 * global fetch (injectable for tests/runtimes without it).
 *
 * The API key is sent as `Authorization: Bearer mrk_...` — never in
 * URLs. Only safe (idempotent) requests are retried.
 */

export interface MeridianClientOptions {
  /** Gateway base URL, e.g. "https://maps.example.com" (no /v1 suffix needed). */
  baseUrl: string;
  /** mrk_... API key. Required for all /v1 endpoints. */
  apiKey: string;
  /** Per-request timeout in ms (default 30000). */
  timeoutMs?: number;
  /** Custom fetch implementation (defaults to globalThis.fetch). */
  fetch?: typeof fetch;
  /** Extra headers merged into every request. */
  headers?: Record<string, string>;
  /** Retries for idempotent (GET/HEAD) requests on 429/503 (default 2). */
  retries?: number;
  /** Base delay for exponential backoff in ms (default 250). */
  retryDelayMs?: number;
}

export class MeridianError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;
  readonly retryAfterSec?: number;
  constructor(status: number, code: string, message: string,
              requestId?: string, retryAfterSec?: number) {
    super(`${status} ${code}: ${message}`);
    this.name = "MeridianError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.retryAfterSec = retryAfterSec;
  }
}

export class MeridianTimeoutError extends MeridianError {
  constructor(timeoutMs: number) {
    super(0, "timeout", `request timed out after ${timeoutMs}ms`);
    this.name = "MeridianTimeoutError";
  }
}

// ---------------- response types (mirror gateway contracts) ----------

export interface MeridianErrorBody {
  error: { code: string; message: string; request_id?: string };
}

export interface GeocodeCoordinate {
  lon: number;
  lat: number;
}

export interface GeocodeBBox {
  min_lon: number;
  min_lat: number;
  max_lon: number;
  max_lat: number;
}

/** Name claim that actually matched the query. Live hits emit this
 *  object (or ``null``). Older stacks may still send a bare string. */
export interface MatchedName {
  name: string;
  kind?: string | null;
  lang?: string | null;
  script?: string | null;
}

/** One search/geocode hit as shaped by the search service. */
export interface SearchResult {
  entity_id: string;
  public_id: string;
  name: string;
  matched_name?: string | MatchedName | null;
  feature_type?: string;
  /** Canonical class (for example ``boundary``). Distinguishes same-name admins. */
  entity_class?: string | null;
  /** Admin-1 name (province/state), not the admin code. */
  admin1?: string | null;
  /** Admin-2 name (municipality/county), not the admin code. */
  admin2?: string | null;
  precision?: string;
  confidence?: string;
  coordinate?: GeocodeCoordinate | null;
  bbox?: GeocodeBBox | null;
  address?: string | null;
  hierarchy?: Record<string, unknown>;
  category?: string | null;
  categories?: string[];
  population?: number | null;
  country_code?: string | null;
  attribution?: Record<string, unknown>;
  licence_domains?: string[];
  score?: number;
  /** Reverse-geocode extras when present. */
  distance_m?: number;
  contained?: boolean;
  generation_id?: string;
  [k: string]: unknown;
}

export interface SearchResponse {
  generation_id?: string | null;
  query?: string | null;
  results: SearchResult[];
  warnings?: string[];
  fields?: Record<string, unknown>;
  conflicts?: unknown[];
  lat?: number;
  lon?: number;
  generation_ids?: string[];
  failed_generation_ids?: string[];
  [k: string]: unknown;
}

/** One ``/v1/autocomplete`` suggestion.
 *  Live autocomplete currently includes ``entity_class`` and ``admin1``.
 *  ``admin2`` is optional because this stack's autocomplete query does
 *  not select ``admin2_name``. */
export interface AutocompleteSuggestion {
  doc_id?: string;
  entity_id?: string;
  public_id?: string;
  name: string;
  display_name?: string;
  feature_type?: string;
  country_code?: string | null;
  locality?: string | null;
  admin1?: string | null;
  admin2?: string | null;
  entity_class?: string | null;
  population?: number | null;
  matched_on?: string;
  lang?: string | null;
  script?: string | null;
  coordinate?: GeocodeCoordinate | null;
  generation_id?: string;
  [k: string]: unknown;
}

export interface AutocompleteResponse {
  generation_id?: string | null;
  query?: string | null;
  suggestions: AutocompleteSuggestion[];
  warnings?: string[];
  generation_ids?: string[];
  failed_generation_ids?: string[];
  [k: string]: unknown;
}

export interface CoverageCell {
  x: number; y: number;
  /** promotable source features in the cell */
  staged: number;
  /** features served by the active search generations */
  served: number;
  /** dominant country (ISO alpha-2) of the cell, if known */
  country: string | null;
}

export interface CoverageCells {
  zoom: number;
  cells: CoverageCell[];
  summary: {
    cells: number; served_cells: number; unserved_cells: number;
    staged_features: number; served_features: number;
  };
}

export interface CoverageAttribution {
  zoom: number;
  countries: Array<{
    country: string; staged_features: number; served_features: number;
    unserved_features: number; served_ratio: number;
    staged_cells: number; unserved_cells: number;
  }>;
  /** ranked list of countries to promote next (most unserved first) */
  promote_next: string[];
  staged_features_indexed: number;
  [k: string]: unknown;
}

export interface FreshnessEntry {
  dataset_id: string;
  /** current | changed | stale | unavailable | not_monitorable | unknown */
  state: string;
  last_check: string | null;
  [k: string]: unknown;
}

export interface FreshnessReport {
  datasets: FreshnessEntry[];
  summary: Record<string, number>;
}

/** One active regional search generation (one per scope). */
export interface SearchRegion {
  generation_id: string;
  scope: string;
  /** ISO alpha-2 country codes the region covers; null for 'global' */
  scope_countries: string[] | null;
  release_id: string;
  doc_count: number;
  name_count: number;
  activated_at: string | null;
}

export interface ActiveIndexes {
  generation_id: string | null;
  regions?: SearchRegion[];
  [k: string]: unknown;
}

/** One regional product: the active spatially-subset `.mrregion` package. */
export interface RegionInfo {
  region_id: string;
  name: string;
  bounds: { west: number; south: number; east: number; north: number };
  countries: string[];
  /** unreleased | current | stale (sources rebuilt/replaced since release) */
  state: "unreleased" | "current" | "stale";
  stale_reasons?: string[];
  active_release: null | {
    release_id: string; version: number; package_sha256: string;
    size_bytes: number; built_at: string; activated_at: string | null;
    contents: Array<{ id: string; kind: string; tile_count?: number;
                      pixels?: number; size_bytes: number; sha256: string }>;
  };
  releases?: Array<{ release_id: string; version: number; status: string;
                     package_sha256: string; size_bytes: number }>;
}

export interface SystemCapabilities {
  version: string;
  families: Record<string, {
    scope?: string;
    description?: string;
    /** Routing family advertises exploratory quality (#46). */
    quality?: string;
  }>;
  scopes: string[];
  auth: string;
  [k: string]: unknown;
}

/** Machine-readable routing assumption (#46). */
export interface RoutingAssumption {
  code: string;
  detail: string;
  unknown_direction_share?: number | null;
}

export interface TilesetInfo {
  tileset_key: string;
  release_id?: string;
  matrix?: string;
  min_zoom?: number;
  max_zoom?: number;
  status?: string;
  tile_count?: number;
  [k: string]: unknown;
}

export interface RasterTilesetInfo {
  tileset_key: string;
  generation: number;
  asset_id: string;
  status: string;
  min_zoom: number;
  max_zoom: number;
  config: {
    bands?: number[];
    format?: string;
    tile_size?: number;
    resampling?: string;
    colormap?: string;
    [k: string]: unknown;
  };
  attribution?: string;
  manifest?: Record<string, unknown>;
  [k: string]: unknown;
}

export interface CoverageSearchScope {
  status?: string;
  documents?: number;
  /** Single active generation scope, or ``federated`` when several are active. */
  scope?: string;
  scopes?: string[];
  [k: string]: unknown;
}

export interface CoverageDimension {
  state?: string;
  entity_count?: number;
  search_doc_count?: number;
  staged_count?: number;
  documents?: number;
  address_count?: number;
  edge_count?: number;
  tileset_count?: number;
  tile_count?: number;
  published_datasets?: number;
  independently_verified_datasets?: number;
  [k: string]: unknown;
}

export interface CoverageDimensions {
  administrative?: CoverageDimension;
  search?: CoverageDimension;
  streets_and_addresses?: CoverageDimension;
  buildings?: CoverageDimension;
  roads_and_routing?: CoverageDimension;
  vector_tiles?: CoverageDimension;
  raster?: CoverageDimension;
  provenance?: CoverageDimension;
  [k: string]: unknown;
}

export interface CoverageCadenceDataset {
  dataset_id?: string;
  status?: string;
  observed_at?: string | null;
  cadence?: string | null;
  /** ``not_performed`` when the gateway classified registered dates only. */
  probe?: string;
  [k: string]: unknown;
}

export interface CoverageCadenceFreshness {
  status?: string;
  summary?: Record<string, number>;
  datasets?: CoverageCadenceDataset[];
  note?: string;
  [k: string]: unknown;
}

export interface CoverageSnapshotDataset {
  dataset_id?: string;
  state?: string;
  last_check?: string | null;
  [k: string]: unknown;
}

export interface CoverageSnapshotFreshness {
  /** ``unknown`` when no snapshot checks are recorded. */
  status?: string;
  datasets?: CoverageSnapshotDataset[];
  summary?: Record<string, number>;
  note?: string;
  [k: string]: unknown;
}

export interface CoverageFreshness {
  cadence?: CoverageCadenceFreshness;
  snapshots?: CoverageSnapshotFreshness;
  [k: string]: unknown;
}

/** ``GET /v1/data/coverage`` including measured dimensions. */
export interface CoverageReport {
  vector_tiles?: Array<Record<string, unknown>>;
  raster_tiles?: Array<Record<string, unknown>>;
  routing?: Record<string, unknown> | null;
  search?: CoverageSearchScope | null;
  states_vocabulary?: string[];
  dimensions?: CoverageDimensions;
  known_gaps?: string[];
  freshness?: CoverageFreshness;
  [k: string]: unknown;
}

export interface DatasetInfo {
  dataset_id: string;
  provider_id?: string;
  title?: string;
  category?: string;
  version?: string | null;
  admission_status?: string;
  licence_domain?: string;
  /** True only when a card records independent review. Registry licence status `verified` is not this claim. */
  independently_verified?: boolean;
  redistributable?: boolean;
  known_limitations?: string[];
  dates?: {
    published?: string | null;
    last_updated?: string | null;
    licence_evaluated?: string | null;
  };
  /** Cadence classification from registered dates; probe is not a live check. */
  staleness?: {
    status?: string;
    age_days?: number | null;
    threshold_days?: number | null;
    warning?: string | null;
    observed_at?: string | null;
    cadence?: string | null;
    probe?: string;
    note?: string;
  };
  licence?: {
    name?: string | null;
    spdx_id?: string | null;
    licence_url?: string | null;
    attribution?: string | null;
    restrictions?: string[];
    permissions?: {
      redistribution?: string;
      commercial_use?: string;
      share_alike?: string;
    };
    verification?: {
      status?: string;
      evaluated_at?: string | null;
      observed_at?: string | null;
      rule_version?: string | null;
    };
  };
  active_releases?: number;
  coverage?: unknown;
  quality?: unknown;
  provider?: string | null;
  [k: string]: unknown;
}

export interface ReleaseInfo {
  release_id: string;
  release_key: string;
  status: string;
  created_at?: string;
  manifest_sha256?: string;
  artifact_count?: number;
  artifacts?: Array<{
    artifact_id: string;
    kind: string;
    sha256: string;
    size_bytes: number;
    record_count?: number;
    download_url: string;
  }>;
  [k: string]: unknown;
}

export interface StyleInfo {
  id: string;
  name: string;
  url: string;
  tileset?: string;
  [k: string]: unknown;
}

export type LonLat = [number, number];

export interface RouteRequest {
  /** [[lon,lat],...] CRS84 order, 2..25 points */
  coordinates: LonLat[];
  profile?: string;            // car | bicycle | pedestrian
  objective?: "fastest" | "shortest";
  alternatives?: number;       // 0..3
  /** Refuse unknown-direction edges instead of both-ways assumption. */
  strict_direction?: boolean;
}

export interface MatrixRequest {
  sources: LonLat[];
  targets: LonLat[];
  profile?: string;
  strict_direction?: boolean;
}

export interface IsochroneRequest {
  coordinate: LonLat;
  profile?: string;
  cost_s?: number;
  strict_direction?: boolean;
}

export interface MapMatchRequest {
  points: Array<LonLat | { lon: number; lat: number }>;
  profile?: string;
  radius_m?: number;
  strict_direction?: boolean;
}

export interface RouteResponse {
  distance_m?: number;
  duration_s?: number;
  warnings?: string[];
  assumptions?: RoutingAssumption[];
  unknown_direction_share?: number | null;
  routing_quality?: string;
  strict_direction?: boolean;
  [k: string]: unknown;
}

const IDEMPOTENT = new Set(["GET", "HEAD"]);

export class MeridianClient {
  private readonly baseUrl: string;
  private readonly apiKey: string;
  private readonly timeoutMs: number;
  private readonly fetchImpl: typeof fetch;
  private readonly extraHeaders: Record<string, string>;
  private readonly retries: number;
  private readonly retryDelayMs: number;

  constructor(opts: MeridianClientOptions) {
    if (!opts.baseUrl) throw new Error("baseUrl is required");
    if (!opts.apiKey || !opts.apiKey.startsWith("mrk_")) {
      throw new Error("apiKey must be a mrk_... gateway key");
    }
    const f = opts.fetch ?? globalThis.fetch;
    if (typeof f !== "function") {
      throw new Error("no fetch implementation available — pass opts.fetch");
    }
    this.baseUrl = opts.baseUrl.replace(/\/+$/, "");
    this.apiKey = opts.apiKey;
    this.timeoutMs = opts.timeoutMs ?? 30_000;
    this.fetchImpl = f.bind(globalThis);
    this.extraHeaders = opts.headers ?? {};
    this.retries = opts.retries ?? 2;
    this.retryDelayMs = opts.retryDelayMs ?? 250;
  }

  // ---------------- internals ----------------

  private async request<T = unknown>(
    method: string, path: string,
    opts: { params?: Record<string, unknown>;
            body?: unknown; signal?: AbortSignal } = {},
  ): Promise<T> {
    const url = new URL(this.baseUrl + path);
    for (const [k, v] of Object.entries(opts.params ?? {})) {
      if (v !== undefined && v !== null) url.searchParams.set(k, String(v));
    }
    const headers: Record<string, string> = {
      Authorization: `Bearer ${this.apiKey}`,
      Accept: "application/json",
      ...this.extraHeaders,
    };
    if (opts.body !== undefined) headers["Content-Type"] = "application/json";

    const attempts = IDEMPOTENT.has(method) ? this.retries + 1 : 1;
    let lastErr: unknown;
    for (let i = 0; i < attempts; i++) {
      if (i > 0) {
        const ra = lastErr instanceof MeridianError
          ? lastErr.retryAfterSec : undefined;
        const delay = ra !== undefined
          ? Math.min(Math.max(ra, 0) * 1000, 30_000)
          : this.retryDelayMs * 2 ** (i - 1);
        await new Promise(r => setTimeout(r, delay));
      }
      try {
        return await this._once<T>(method, url, headers, opts);
      } catch (e) {
        lastErr = e;
        const retryable = e instanceof MeridianError &&
          (e.status === 429 || e.status === 503);
        if (!retryable || i === attempts - 1) throw e;
      }
    }
    throw lastErr;
  }

  /** Caller signal plus per-request timeout; timer survives past response headers. */
  private createRequestAbortScope(callerSignal?: AbortSignal): {
    signal: AbortSignal;
    dispose: () => void;
    resetIdleTimer: () => void;
    throwIfTimedOut: (e: unknown) => never;
  } {
    const ctrl = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const onCallerAbort = () => ctrl.abort(callerSignal?.reason);
    const armTimer = () => {
      if (timer !== undefined) clearTimeout(timer);
      timer = setTimeout(() => ctrl.abort("timeout"), this.timeoutMs);
    };
    armTimer();
    if (callerSignal) {
      if (callerSignal.aborted) ctrl.abort(callerSignal.reason);
      else callerSignal.addEventListener("abort", onCallerAbort, { once: true });
    }
    return {
      signal: ctrl.signal,
      resetIdleTimer: armTimer,
      dispose: () => {
        if (timer !== undefined) clearTimeout(timer);
        callerSignal?.removeEventListener("abort", onCallerAbort);
      },
      throwIfTimedOut: (e: unknown): never => {
        if (ctrl.signal.aborted && callerSignal?.aborted !== true) {
          throw new MeridianTimeoutError(this.timeoutMs);
        }
        throw e;
      },
    };
  }

  private async readBodyText(resp: Response, signal: AbortSignal): Promise<string> {
    if (!resp.body) return "";
    const timeoutMs = this.timeoutMs;
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    const onAbort = () => { void reader.cancel(signal.reason); };
    signal.addEventListener("abort", onAbort, { once: true });
    const throwIfAborted = () => {
      if (!signal.aborted) return;
      if (signal.reason === "timeout") {
        throw new MeridianTimeoutError(timeoutMs);
      }
      throw new DOMException("Aborted", "AbortError");
    };
    try {
      let out = "";
      for (;;) {
        throwIfAborted();
        let chunk: ReadableStreamReadResult<Uint8Array>;
        try {
          chunk = await reader.read();
        } catch {
          throwIfAborted();
          throw new DOMException("Aborted", "AbortError");
        }
        throwIfAborted();
        if (chunk.done) break;
        if (chunk.value?.length) {
          out += decoder.decode(chunk.value, { stream: true });
        }
      }
      throwIfAborted();
      out += decoder.decode();
      return out;
    } finally {
      signal.removeEventListener("abort", onAbort);
    }
  }

  /**
   * Return a Response whose body honours abort/timeout. ``idleTimeout`` resets
   * the deadline after each chunk (for streaming/binary downloads).
   */
  private bindAbortToResponseBody(
    resp: Response,
    scope: ReturnType<MeridianClient["createRequestAbortScope"]>,
    idleTimeout: boolean,
  ): Response {
    if (!resp.body) {
      scope.dispose();
      return resp;
    }
    const reader = resp.body.getReader();
    let finished = false;
    const finish = () => {
      if (!finished) {
        finished = true;
        scope.dispose();
      }
    };
    const onAbort = () => { void reader.cancel(scope.signal.reason); };
    scope.signal.addEventListener("abort", onAbort, { once: true });
    const timeoutMs = this.timeoutMs;

    const stream = new ReadableStream<Uint8Array>({
      async pull(controller) {
        if (idleTimeout) scope.resetIdleTimer();
        try {
          const { done, value } = await reader.read();
          if (scope.signal.aborted) {
            scope.signal.removeEventListener("abort", onAbort);
            finish();
            controller.error(scope.signal.reason === "timeout"
              ? new MeridianTimeoutError(timeoutMs)
              : new DOMException("Aborted", "AbortError"));
            return;
          }
          if (done) {
            scope.signal.removeEventListener("abort", onAbort);
            finish();
            controller.close();
            return;
          }
          if (value) controller.enqueue(value);
        } catch (err) {
          scope.signal.removeEventListener("abort", onAbort);
          finish();
          if (scope.signal.aborted && scope.signal.reason === "timeout") {
            controller.error(new MeridianTimeoutError(timeoutMs));
            return;
          }
          controller.error(err);
        }
      },
      cancel(reason) {
        scope.signal.removeEventListener("abort", onAbort);
        finish();
        return reader.cancel(reason);
      },
    });

    return new Response(stream, {
      status: resp.status,
      statusText: resp.statusText,
      headers: resp.headers,
    });
  }

  private async _once<T>(
    method: string, url: URL, headers: Record<string, string>,
    opts: { body?: unknown; signal?: AbortSignal },
  ): Promise<T> {
    const scope = this.createRequestAbortScope(opts.signal);
    let resp: Response;
    try {
      resp = await this.fetchImpl(url, {
        method, headers,
        body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
        signal: scope.signal,
      });
    } catch (e) {
      scope.dispose();
      return scope.throwIfTimedOut(e);
    }
    let text: string;
    try {
      text = await this.readBodyText(resp, scope.signal);
    } catch (e) {
      return scope.throwIfTimedOut(e);
    } finally {
      scope.dispose();
    }
    let data: unknown = null;
    if (text) {
      try { data = JSON.parse(text); }
      catch { data = text; }
    }
    if (!resp.ok) {
      const errBody = data as MeridianErrorBody | null;
      const code = errBody?.error?.code ?? "http_error";
      const msg = errBody?.error?.message ?? resp.statusText;
      const raRaw = resp.headers.get("retry-after");
      let retryAfterSec: number | undefined;
      if (raRaw) {
        const n = Number(raRaw);
        if (Number.isFinite(n)) retryAfterSec = n;
      }
      throw new MeridianError(resp.status, code, msg,
                              errBody?.error?.request_id ??
                              resp.headers.get("x-request-id") ?? undefined,
                              retryAfterSec);
    }
    return data as T;
  }

  /**
   * Raw fetch for binary endpoints (artifact downloads, tiles).
   * Timeout is an idle deadline: it resets while the body keeps producing chunks.
   * Pass ``signal`` to cancel body reads after headers arrive.
   */
  async fetchBinary(path: string,
                    opts: { signal?: AbortSignal;
                            headers?: Record<string, string> } = {}
                   ): Promise<Response> {
    const url = this.baseUrl + path;
    const scope = this.createRequestAbortScope(opts.signal);
    let resp: Response;
    try {
      resp = await this.fetchImpl(url, {
        headers: { Authorization: `Bearer ${this.apiKey}`,
                   ...this.extraHeaders, ...opts.headers },
        signal: scope.signal,
      });
    } catch (e) {
      scope.dispose();
      return scope.throwIfTimedOut(e);
    }
    return this.bindAbortToResponseBody(resp, scope, true);
  }

  private get<T>(path: string,
                 params?: Record<string, unknown>,
                 signal?: AbortSignal): Promise<T> {
    return this.request<T>("GET", path, { params, signal });
  }

  private post<T>(path: string, body: unknown,
                  signal?: AbortSignal): Promise<T> {
    return this.request<T>("POST", path, { body, signal });
  }

  // ---------------- system ----------------

  systemHealth(): Promise<{ ok: boolean; service?: string;
                           version?: string }> {
    return this.get("/health");
  }

  systemCapabilities(): Promise<SystemCapabilities> {
    return this.get("/v1/system/capabilities");
  }

  // ---------------- search / geocode ----------------

  search(q: string, params: {
    lang?: string; country?: string; type?: string;
    category?: string; limit?: number;
    bbox?: string; proximity?: string; viewbox?: string;
    /** restrict to one regional search generation (see regions()) */
    region?: string;
  } = {}, signal?: AbortSignal): Promise<SearchResponse> {
    return this.get("/v1/search", { q, ...params }, signal);
  }

  autocomplete(q: string, params: {
    lang?: string; limit?: number; country?: string; region?: string;
    proximity?: string;
  } = {}, signal?: AbortSignal): Promise<AutocompleteResponse> {
    return this.get("/v1/autocomplete", { q, ...params }, signal);
  }

  geocodeForward(q: string, params: {
    lang?: string; country?: string; type?: string;
    category?: string; limit?: number; bbox?: string;
    proximity?: string; region?: string;
  } = {}, signal?: AbortSignal): Promise<SearchResponse> {
    return this.get("/v1/geocode/forward", { q, ...params }, signal);
  }

  geocodeStructured(fields: {
    country?: string; region?: string; locality?: string;
    neighbourhood?: string; street?: string;
    house_number?: string; postal_code?: string;
    q?: string; category?: string; limit?: number;
  }, signal?: AbortSignal): Promise<SearchResponse> {
    return this.get("/v1/geocode/structured", fields, signal);
  }

  geocodeReverse(lat: number, lon: number,
                 params: { limit?: number; region?: string } = {},
                 signal?: AbortSignal): Promise<SearchResponse> {
    return this.get("/v1/geocode/reverse",
                    { lat, lon, ...params }, signal);
  }

  // ---------------- routing ----------------

  route(req: RouteRequest, signal?: AbortSignal): Promise<RouteResponse> {
    return this.post("/v1/routing/route", req, signal);
  }

  matrix(req: MatrixRequest, signal?: AbortSignal): Promise<unknown> {
    return this.post("/v1/routing/matrix", req, signal);
  }

  nearest(lon: number, lat: number,
          params: { max_m?: number; limit?: number } = {},
          signal?: AbortSignal): Promise<unknown> {
    return this.get("/v1/routing/nearest",
                    { lon, lat, ...params }, signal);
  }

  isochrone(req: IsochroneRequest,
            signal?: AbortSignal): Promise<unknown> {
    return this.post("/v1/routing/isochrone", req, signal);
  }

  mapMatch(req: MapMatchRequest,
           signal?: AbortSignal): Promise<unknown> {
    return this.post("/v1/routing/map-match", req, signal);
  }

  /** Extract ``qc`` from a map-match response when the gateway provides it. */
  static mapMatchQc(result: unknown): Record<string, unknown> | null {
    if (!result || typeof result !== "object") return null;
    const qc = (result as { qc?: unknown }).qc;
    if (!qc || typeof qc !== "object") return null;
    return qc as Record<string, unknown>;
  }

  /**
   * Prefer embedded ``qc``; otherwise count edge-transition breaks from
   * ``matches`` rows that carry from/to node ids (client-side only).
   */
  static mapMatchSummary(result: unknown): Record<string, unknown> | null {
    if (!result || typeof result !== "object") return null;
    const embedded = MeridianClient.mapMatchQc(result);
    if (
      embedded &&
      ("edge_transition_break_count" in embedded ||
        "match_fraction" in embedded)
    ) {
      return embedded;
    }
    const matches = (result as { matches?: unknown }).matches;
    if (!Array.isArray(matches)) return embedded;
    let matched = 0;
    let breaks = 0;
    let prevNodes: [unknown, unknown] | null = null;
    for (const row of matches) {
      if (!row || typeof row !== "object") {
        prevNodes = null;
        continue;
      }
      const edgeId = (row as { edge_id?: unknown }).edge_id;
      if (edgeId == null) {
        prevNodes = null;
        continue;
      }
      matched += 1;
      const a =
        (row as { from_node?: unknown; u?: unknown }).from_node ??
        (row as { u?: unknown }).u;
      const b =
        (row as { to_node?: unknown; v?: unknown }).to_node ??
        (row as { v?: unknown }).v;
      if (a == null || b == null) {
        prevNodes = null;
        continue;
      }
      if (prevNodes && a !== prevNodes[0] && a !== prevNodes[1]
          && b !== prevNodes[0] && b !== prevNodes[1]) {
        breaks += 1;
      }
      prevNodes = [a, b];
    }
    return {
      point_count: matches.length,
      matched_count: matched,
      match_fraction: matches.length ? matched / matches.length : 0,
      edge_transition_break_count: breaks,
      note:
        "Client-side summary — not GPS accuracy; prefer gateway qc when present",
    };
  }

  /**
   * Lightweight alternatives diversity summary from a route response.
   * Mirrors Python ``MeridianClient.route_alternatives_summary`` (client-side
   * only — does not invent routes).
   */
  static routeAlternativesSummary(result: unknown): Record<string, unknown> | null {
    if (!result || typeof result !== "object") return null;
    const alts = (result as { alternatives?: unknown }).alternatives;
    if (!Array.isArray(alts)) return null;
    const stretches: number[] = [];
    const shares: number[] = [];
    for (const a of alts) {
      if (!a || typeof a !== "object") continue;
      const stretch = Number((a as { stretch?: unknown }).stretch);
      const share = Number((a as { shared_fraction?: unknown }).shared_fraction);
      if (Number.isFinite(stretch)) stretches.push(stretch);
      if (Number.isFinite(share)) shares.push(share);
    }
    const diversity = shares.length
      ? shares.reduce((s, x) => s + (1 - x), 0) / shares.length
      : null;
    return {
      alternative_count: alts.length,
      stretch_min: stretches.length ? Math.min(...stretches) : null,
      stretch_max: stretches.length ? Math.max(...stretches) : null,
      shared_fraction_mean: shares.length
        ? shares.reduce((s, x) => s + x, 0) / shares.length
        : null,
      diversity_score: diversity,
      note: "Client-side penalty-method QC only — not traffic-aware.",
    };
  }

  /** True when a failed request indicates gateway drain (503). */
  static isGatewayDraining(err: unknown): boolean {
    if (!(err instanceof MeridianError)) return false;
    if (err.status !== 503) return false;
    const code = (err.code || "").toLowerCase();
    const msg = (err.message || "").toLowerCase();
    return code.includes("drain") || msg.includes("drain")
      || code === "service_unavailable" || code === "gateway_draining";
  }

  // ---------------- tiles / raster / styles ----------------

  tilesets(signal?: AbortSignal): Promise<{ tilesets: TilesetInfo[] }> {
    return this.get("/v1/tiles", undefined, signal);
  }

  rasterAssets(signal?: AbortSignal): Promise<{
    assets: Array<Record<string, unknown>>;
  }> {
    return this.get("/v1/raster/assets", undefined, signal);
  }

  rasterTilesets(signal?: AbortSignal): Promise<{
    tilesets: RasterTilesetInfo[];
  }> {
    return this.get("/v1/raster/tilesets", { status: "active" }, signal);
  }

  /** URL for a raster tile — use with fetchBinary or as a style source. */
  rasterTileUrl(tilesetKey: string, z: number, x: number, y: number,
                fmt: "png" | "webp" | "terrarium" = "png"): string {
    return `${this.baseUrl}/v1/raster/tilesets/${encodeURIComponent(tilesetKey)}` +
      `/${z}/${x}/${y}.${fmt}`;
  }

  styles(signal?: AbortSignal): Promise<{ styles: StyleInfo[] }> {
    return this.get("/v1/styles", undefined, signal);
  }

  style(name: string, signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.get(`/v1/styles/${encodeURIComponent(name)}`,
                    undefined, signal);
  }

  // ---------------- data catalogue ----------------

  // ---------------- regions / coverage / freshness ----------------

  /** Active regional search generations (federated by default). */
  regions(signal?: AbortSignal): Promise<ActiveIndexes> {
    return this.get("/v1/indexes/active", undefined, signal);
  }

  /** Regional products with their active offline package + staleness. */
  regionPackages(signal?: AbortSignal): Promise<{ regions: RegionInfo[] }> {
    return this.get("/v1/data/regions", undefined, signal);
  }

  regionPackage(regionId: string,
                signal?: AbortSignal): Promise<RegionInfo> {
    return this.get(`/v1/data/regions/${encodeURIComponent(regionId)}`,
                    undefined, signal);
  }

  /** Download path of the active package (verify against the
   *  X-Checksum-Sha256 response header / RegionInfo.package_sha256). */
  regionPackagePath(regionId: string): string {
    return `/v1/data/regions/${encodeURIComponent(regionId)}/package`;
  }

  /** Family-level coverage summary (tiles, raster, routing, search)
   *  plus measured dimensions, known gaps, and cadence/snapshot freshness.
   *  ``independently_verified_datasets`` is not implied by licence verified. */
  coverage(signal?: AbortSignal): Promise<CoverageReport> {
    return this.get("/v1/data/coverage", undefined, signal);
  }

  /** Measured per-cell coverage: staged vs served feature counts.
   *  bbox = "west,south,east,north" (optional). */
  coverageCells(params: { zoom?: number; bbox?: string } = {},
                signal?: AbortSignal): Promise<CoverageCells> {
    return this.get("/v1/data/coverage/cells", params, signal);
  }

  /** Per-country gap attribution and ranked "promote next" list. */
  coverageAttribution(params: { zoom?: number; limit?: number } = {},
                      signal?: AbortSignal): Promise<CoverageAttribution> {
    return this.get("/v1/data/coverage/attribution", params, signal);
  }

  /** Artifact-bounds grid for one family (vector_tiles|raster_tiles|
   *  routing). Conservative: a cell counts if it intersects the bounds. */
  coverageGrid(params: { zoom?: number } = {},
               signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.get("/v1/data/coverage/grid", params, signal);
  }

  coverageGaps(bbox: string, params: { zoom?: number; family?: string } = {},
               signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.get("/v1/data/coverage/gaps", { bbox, ...params }, signal);
  }

  /** Raster datasets/assets in the data catalogue. */
  rasterCatalogue(signal?: AbortSignal): Promise<Record<string, unknown>> {
    return this.get("/v1/data/raster", undefined, signal);
  }

  /** Source freshness per dataset (current/changed/stale/unknown...). */
  freshness(signal?: AbortSignal): Promise<FreshnessReport> {
    return this.get("/v1/data/freshness", undefined, signal);
  }

  datasets(signal?: AbortSignal): Promise<{ datasets: DatasetInfo[] }> {
    return this.get("/v1/data/datasets", undefined, signal);
  }

  releases(datasetId?: string,
           signal?: AbortSignal): Promise<{ releases: ReleaseInfo[] }> {
    return this.get("/v1/data/releases",
                    datasetId ? { dataset_id: datasetId } : undefined,
                    signal);
  }

  release(releaseKey: string,
           signal?: AbortSignal): Promise<ReleaseInfo> {
    return this.get(`/v1/data/releases/${encodeURIComponent(releaseKey)}`,
                    undefined, signal);
  }

  /** Download URL path for an artifact (fetch via fetchBinary). */
  artifactPath(artifactId: string): string {
    return `/v1/data/artifacts/${encodeURIComponent(artifactId)}`;
  }

  artifactBytes(artifactId: string,
                signal?: AbortSignal): Promise<ArrayBuffer> {
    return this.fetchBinary(this.artifactPath(artifactId),
                            { signal })
      .then(r => {
        if (!r.ok) throw new MeridianError(
          r.status, "http_error", r.statusText);
        return r.arrayBuffer();
      });
  }
}

export {
  autocompleteCase,
  reverseCase,
  searchRelevanceCase,
  suiteDocument,
} from "./fixtures.js";
export type {
  AutocompleteCase,
  RelevanceCase,
  ReverseCase,
} from "./fixtures.js";
export {
  acceptHeaders,
  DEFAULT_MAJOR,
  negotiate,
  parseServerVersions,
  SUPPORTED_MAJORS,
} from "./apiVersion.js";
export {
  applyAuthHeaders,
  authModeInventory,
  bearerHeader,
} from "./auth.js";
export {
  inventoryClientBudgets,
  planSdkRateLimits,
} from "./rateLimit.js";
export type { ClientBudget } from "./rateLimit.js";

