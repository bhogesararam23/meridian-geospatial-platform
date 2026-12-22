# syntax=docker/dockerfile:1
# Meridian application image (GEO-0010 self-hosted deployment).
# One image for every service role; docker-compose.deploy.yml selects
# the uvicorn app via `command`. Also contains the built web map at
# /app/web (renderer/dist) for the nginx `web` service to serve.
#
# ADR-0019 / #63: native kernels are experimental and excluded from this
# product image. The runtime stage excludes Rust/Go toolchains and does not
# COPY native/rust or native/go binaries. Opt-in env flags
# (MERIDIAN_RUST_ROUTER, MERIDIAN_ACQUIRE_USE_GO, ...) stay off in deploy.
# A future promote disposition may add a MERIDIAN_NATIVE_KERNELS
# feature-flagged stage; until then CI
# (scripts/check_native_kernels_image.py) asserts natives are absent.
#
# Base digests: bump via Renovate/Dependabot or `docker buildx imagetools inspect`.

# --- web map build (original Meridian renderer, no external assets) ---
FROM node:22-alpine@sha256:2dcba0c1231f6aeb65339ab6c76a46f4c1e5f697de5a48243abdcbf50edbc498 AS webbuild
WORKDIR /web
COPY renderer/package.json renderer/package-lock.json ./
RUN npm ci
COPY renderer/ ./
RUN npm run build

# --- python runtime ---
FROM python:3.15-slim@sha256:614f36057c9e5cc2d5e0f537d9e6986170e27bc010d05aefe969ab3e11da9f5f
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements.txt requirements-raster.txt ./
RUN pip install -r requirements.txt -r requirements-raster.txt

COPY meridian ./meridian
COPY scripts/render_browser_config.py ./scripts/render_browser_config.py
COPY --from=webbuild /web/dist ./web

# Non-root runtime; /data is the object-store + raster cache mount (compose volumes).
RUN groupadd --gid 1000 meridian \
    && useradd --uid 1000 --gid meridian --home-dir /app --shell /usr/sbin/nologin meridian \
    && mkdir -p /data \
    && chown -R meridian:meridian /app /data

USER meridian

# Default: API gateway on 8000. Compose overrides `command` and port per role.
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status == 200 else 1)"]
CMD ["python", "-m", "uvicorn", "meridian.gateway.server:app", \
     "--host", "0.0.0.0", "--port", "8000"]
