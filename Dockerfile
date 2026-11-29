FROM node:24-bookworm-slim AS frontend
WORKDIR /build/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/opt/browsers AUTOPILOT_DATA_DIR=/data
WORKDIR /app
COPY requirements.txt .
RUN apt-get update && apt-get install --no-install-recommends -y ca-certificates git libatomic1 \
    && pip install --no-cache-dir -r requirements.txt \
    && python -m playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 autopilot \
    && mkdir /data && chown autopilot:autopilot /data
COPY autopilot/ ./autopilot/
COPY --from=frontend /build/web/out ./web/out
USER autopilot
EXPOSE 8788
CMD ["python", "-m", "autopilot.container"]
