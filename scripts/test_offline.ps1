#!/usr/bin/env pwsh
# Run the Meridian offline test suite without PostGIS (#147).
$ErrorActionPreference = "Stop"
$env:MERIDIAN_PG_OPTIONAL = "1"
python -m pytest -q -p no:cacheprovider @args
exit $LASTEXITCODE
