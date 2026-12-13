/** Offline search evaluation fixtures for Meridian TypeScript SDK consumers. */

export type RelevanceCase = {
  query_id: string;
  query?: string;
  expected_ids: string[];
  results: { entity_id: string }[];
};

export type AutocompleteCase = {
  query_id: string;
  query: string;
  expected_ids: string[];
  suggestions: { entity_id: string }[];
};

export type ReverseCase = {
  query_id: string;
  lon: number;
  lat: number;
  expected_ids: string[];
  results: { entity_id: string }[];
};

export function searchRelevanceCase(opts: {
  query_id: string;
  expected_ids: string[];
  ranked_ids: string[];
  query?: string;
}): RelevanceCase {
  return {
    query_id: opts.query_id,
    query: opts.query,
    expected_ids: opts.expected_ids.map(String),
    results: opts.ranked_ids.map((id) => ({ entity_id: String(id) })),
  };
}

export function autocompleteCase(opts: {
  query_id: string;
  query: string;
  expected_ids: string[];
  suggestion_ids: string[];
}): AutocompleteCase {
  return {
    query_id: opts.query_id,
    query: opts.query,
    expected_ids: opts.expected_ids.map(String),
    suggestions: opts.suggestion_ids.map((id) => ({ entity_id: String(id) })),
  };
}

export function reverseCase(opts: {
  query_id: string;
  lon: number;
  lat: number;
  expected_ids: string[];
  ranked_ids: string[];
}): ReverseCase {
  return {
    query_id: opts.query_id,
    lon: opts.lon,
    lat: opts.lat,
    expected_ids: opts.expected_ids.map(String),
    results: opts.ranked_ids.map((id) => ({ entity_id: String(id) })),
  };
}

export function suiteDocument(
  cases: object[],
  opts?: { suite_id?: string; kind?: string },
) {
  return {
    suite_id: opts?.suite_id ?? "local",
    kind: opts?.kind ?? "search_relevance",
    case_count: cases.length,
    cases,
    note:
      "SDK fixture document — offline evaluation only; not live traffic.",
  };
}
