# ShotSift web app — CPU-only image. Data (SQLite + uploads) lives in the /data volume.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY models ./models
COPY src ./src

# Host checkouts may be 0660; make code world-readable, owned by root, not writable by the app user.
RUN chmod -R a+rX,go-w /app \
    && useradd --system --uid 10001 --no-create-home shotsift \
    && mkdir -p /data && chown shotsift /data

ARG GIT_SHA=dev
ENV SHOTSIFT_DATA_DIR=/data \
    SHOTSIFT_HOST=0.0.0.0 \
    SHOTSIFT_PORT=8080 \
    SHOTSIFT_GIT_SHA=${GIT_SHA}
LABEL org.opencontainers.image.title="shotsift" \
      org.opencontainers.image.revision="${GIT_SHA}" \
      org.opencontainers.image.licenses="Apache-2.0"

USER shotsift
EXPOSE 8080
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=4).status == 200 else 1)"]
CMD ["python", "-m", "src.web"]
