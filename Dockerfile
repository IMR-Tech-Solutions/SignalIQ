FROM node:24-bookworm-slim AS web
WORKDIR /web
ENV NEXT_TELEMETRY_DISABLED=1
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/ .
RUN npm run build

FROM python:3.12-slim-bookworm AS backend
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=10001:10001 backend/ .
USER 10001
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","3000"]

FROM backend AS fetcher
USER root
RUN apt-get update && apt-get install -y --no-install-recommends chromium libatomic1 poppler-utils ca-certificates && rm -rf /var/lib/apt/lists/*
ENV HOME=/tmp
USER 10001

FROM fetcher AS test
USER root
RUN pip install --no-cache-dir pytest==9.2.0 httpx==0.29.0
COPY --chown=10001:10001 tests/ tests/
USER 10001
CMD ["python","-m","pytest","-p","no:cacheprovider","-q","tests"]

FROM backend
COPY --from=web --chown=10001:10001 /web/out /app/static
