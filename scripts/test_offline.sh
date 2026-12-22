#!/usr/bin/env bash
# Run the Meridian offline test suite without PostGIS (#147).
set -euo pipefail
export MERIDIAN_PG_OPTIONAL=1
exec python -m pytest -q -p no:cacheprovider "$@"
