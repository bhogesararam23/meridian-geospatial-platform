# meridian-client (Python)

Standard-library-only client for the Meridian API gateway; mirrors the
TypeScript SDK (`sdks/typescript`).

```python
from meridian_client import MeridianClient

mc = MeridianClient("https://maps.example.com", "mrk_...")
mc.search("Zürich", country="CH", region="ch")
mc.route([(8.54, 47.37), (9.37, 47.42)], profile="car", alternatives=2)
mc.download_region_package("ch", "ch.mrregion")      # SHA-256 verified
catalog = mc.datasets()  # DatasetInfo items: licence, verification, limitations
hit = mc.geocode_forward("Utrecht", country="NL")["results"][0]
# hit["entity_class"], hit["admin1"], hit["admin2"] when the search service supplies them
```

`datasets()` returns the gateway JSON unchanged. Each item is documented as
`meridian_client.DatasetInfo` (TypedDict), matching the TypeScript SDK.
Transparency fields — SPDX, attribution, verification status/timestamps,
known limitations, and cadence staleness — are passed through when present
and are not filled in by the client. `independently_verified` is true only
when the card records an independent review; registry licence status
`verified` is not that claim.

Search/geocode hits are documented as `GeocodeHit` (`entity_class`,
`admin1`, `admin2` names). Autocomplete suggestions currently include
`entity_class` and `admin1`; `admin2` is typed optionally and is not
invented when absent. `coverage()` is documented as `CoverageReport`,
including search `scope`, measured `dimensions`, and `freshness`
cadence/snapshot summaries. Provenance `independently_verified_datasets`
is not implied by licence status `verified`.

Behaviour you can rely on (all covered by `tests/test_python_sdk.py`):

* the API key travels only in `Authorization: Bearer …`, never in a URL or `repr()`;
* redirects are refused (`MeridianError(code="redirect_refused")`) so the key
  cannot be forwarded to another host;
* only GET/HEAD are retried (429/503, exponential backoff, `Retry-After`
  honoured up to 30 s); POST is never retried;
* downloads stream to `<dest>.part`, are checked against the published
  SHA-256 (`X-Checksum-Sha256` and the region record), and the file is removed
  on mismatch — an unverifiable download is reported `verified: False`;
* a parity test fails if the TypeScript SDK gains an endpoint the Python SDK
  lacks, or if the gateway's OpenAPI snapshot has a client endpoint with no
  method.

Not covered: async I/O, pagination helpers, operator endpoints
(`/v1/admin/*`, `/v1/usage`, `/v1/raster/cache`). Those routes use
`X-Admin-Token` alone (`MERIDIAN_ADMIN_TOKEN`); an API key is neither
required nor sufficient.
Run the tests: `python -m pytest tests/test_python_sdk.py` (the gateway
contract tests need the PostGIS test database).
