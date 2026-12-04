# syntax=docker/dockerfile:1
# Meridian application image (GEO-0010 self-hosted deployment).
# One image for every service role; docker-compose.deploy.yml selects
# the uvicorn app via `command`. Also contains the built web map at
# /app/web (renderer/dist) for the nginx `web` service to serve.

# --- web map build (original Meridian renderer, no external assets) ---
FROM node:20-alpine AS webbuild
WORKDIR /web
COPY renderer/package.json renderer/package-lock.json ./
RUN npm ci
COPY renderer/ ./
RUN npm run build

# --- python runtime ---
FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements.txt requirements-raster.txt ./
RUN pip install -r requirements.txt -r requirements-raster.txt

COPY meridian ./meridian
COPY db ./db
COPY --from=webbuild /web/dist ./web

# Default: API gateway on 8000. Compose overrides `command` per role.
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "meridian.gateway.server:app", \
     "--host", "0.0.0.0", "--port", "8000"]
