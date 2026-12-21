# GEO-0015 Research Register

Full report: [`docs/research/REGIONAL_EXPANSION_GEO0015.md`](../../../docs/research/REGIONAL_EXPANSION_GEO0015.md).

## Methodology

- **Fail-closed legal gate:** A region cannot be selected if core datasets lack verified redistribution/commercial-use permission or require unresolved legal review (L1–L12). Numeric scores (max 35) never override legal or factual restrictions.
- **Delaware baseline preserved:** Delaware (`US-DE`) remains the initial MVP product region (`docs/product/MVP_REGION.md`).

## Ranked Regional Candidate Matrix (Verified 2026-12-21)

| Rank | Macro-Region | Candidate | Legal Gate | Score (/35) | Disposition | Key Primary Evidence / Blocker |
|---:|---|---|---|---:|---|---|
| 0 | United States | Delaware (`US-DE`) | PASS (PD) | 28 | **Baseline MVP (preserved)** | TIGER/GNIS/NHD PD; `oneway=unknown` disclosed |
| **1** | **Europe** | **Netherlands (`NL`)** | **PASS (CC0 / CC-BY-4.0)** | **33** | **SELECTED (Primary Next Region)** | Live PDOK OGC API Features: BRK Bestuurlijke Gebieden (`CC-BY-4.0`) + BGT (`CC0-1.0`), CRS84, EU HVD |
| **2** | **United States** | **Maryland (`US-MD`)** | **PASS (PD + restriction)** | **30** | **SELECTED (Contiguous US Wave 2)** | Borders DE; TIGER/GNIS PD + USDOT NAD (`accepted_with_restrictions`, mailing-list notice) |
| 3 | Europe | United Kingdom (`GB`) | PASS (OGL v3) | 26 | Deferred (Tier 1B) | OS OpenData OGL v3 (Boundary-Line, Open Names/Roads/Rivers); heavier bulk ZIP/GML |
| 4 | Oceania | Australia (`AU`) | CONDITIONAL (L5) | 26 | Deferred | ABS ASGS CC BY 4.0; G-NAF mail-generation carve-out (L5) |
| 5 | Southeast Asia | Singapore (`SG`) | CONDITIONAL | 24 | Deferred | `data.gov.sg` SG-ODL-1.0 requires full clause review |
| 6 | East Asia | Japan (`JP`) | BLOCKED (L6) | 22 | Deferred | GSI PDL 1.0 fundamental-survey application caveat (L6) |
| 7 | South America | Brazil (`BR`) | FAIL (L7) | 18 | Rejected / Quarantined | IBGE explicit reuse terms unresolved (L7) |
| 8 | Africa | South Africa (`ZA`) / HDX | FAIL (L9) | 15 | Rejected / Quarantined | CD:NGI unclear terms; HDX COD-AB CC-BY-3.0-IGO non-endorsement (L9) |
| 9 | India | India (`IN`) | FAIL | 14 | Rejected / Quarantined | Survey of India / Bhuvan unclear redistribution; uneven GODL |
| 10 | Middle East & Central Asia | UAE / Kazakhstan | FAIL | 7 | Rejected | No verified anonymous redistributable NMA open-data feed |
