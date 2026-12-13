# Database, object storage, and backups

**Purpose:** Say where bytes live.

**Last verified:** 2026-12-13.

## Postgres

`meridian/db.py` connects with `MERIDIAN_PG_HOST`, `MERIDIAN_PG_PORT`, `MERIDIAN_PG_USER`, `MERIDIAN_PG_DB`, and `MERIDIAN_PG_PASSWORD`. There is no password in the repository. `docker-compose.yml` requires `MERIDIAN_PG_PASSWORD` and publishes PostGIS on `127.0.0.1:55432` by default. The volume name is `pgdata`. Do not remove that volume to "reset" a test. Tests that call `truncate_canonical` must use another database.

Migrations are ordered SQL files in `db/migrations/`, applied by `meridian db migrate`. `0001` is the canonical core. `0008` is tile tilesets. `0009` is search. `0010` and `0011` are routing. `0012` is raster. `0013` is API keys and usage. `0019` is coverage cells.

Transactions: the gateway commits the rate-limit update before it calls upstream, then opens a second connection for the usage insert. Release builds and workflow stages commit on their own connections. There is no application-level distributed transaction across the gateway and the search service.

## Object storage

`meridian/storage/__init__.py` defines `LocalStore` and `S3Store`.

- Keys are content-addressed. `put` and `put_file` hash the bytes and refuse a key that does not contain that digest.
- An existing object is hashed again before it is reused. A same-size different body raises `IntegrityError`. The S3 ETag is not treated as SHA-256.
- `put_file` copies or uploads in chunks. The local 48 MiB test in `tests/test_storage_stream.py` asserts a tracemalloc peak under 6 MiB. That test was not re-run on 2026-12-13.
- S3 `put_file` uses 8 MiB parts and at most four concurrent parts. A failed upload aborts incomplete multipart uploads for that key.
- The S3 client sets checksum calculation to `when_required`. A live adobe/s3mock on `127.0.0.1:59000` rejected `CompleteMultipartUpload` when boto3 attached CRC32. After that setting, a 9 MiB upload in `tests/test_storage.py` passed. That is s3mock, not AWS S3.

`get` on either store still reads a whole object into memory. Range reads exist for both.

## Archives versus the database

Source snapshots live in the archive store (`meridian/archive/store.py`). Release GeoJSON, manifests, tile parts, and PMTiles live in the object store. The release row stores a locator and a sha256. The tileset row stores `pmtiles_locator` and `pmtiles_sha256`.

CAS operator surface (Python CLI + optional Go acquire **0.1.10**): `archive list|inventory|stat|has|verify|verify-blobs|purge-tmp`. `purge_tmp` removes only `.tmp-` crash leftovers under `blobs/`; completed objects and the ledger are never touched.

Routing edges for the Delaware graph remain rows in Postgres for the online service. The active generation also has a content-addressed package recorded at `stats.package.key` (`routing/graph/<sha256>.mrgpkg.json.gz` in the object store). `package.publish` writes that locator; `OfflineRoutingService.from_generation` loads it. Online serving still reads edge rows unless a later change opts into the package path.

## Backup

`docs/deployment/SELF_HOSTED.md` describes deployment. A point-in-time recovery drill was not run. A `pg_dump` is not a PITR drill. The pilot volume was not deleted.
