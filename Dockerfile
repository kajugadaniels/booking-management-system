# ---- Runtime image ----
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential gcc libpq-dev netcat-openbsd \
    && rm -rf /var/lib/apt/lists/*

# Dependencies first (better caching)
COPY requirements.txt /app/requirements.txt
RUN pip install --upgrade pip && pip install -r requirements.txt

# App code
COPY . /app

# Non-root user
RUN useradd -u 10001 -m appuser && chown -R appuser:appuser /app
USER appuser

# Entrypoint
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8000

# Simple healthcheck (hits /healthz)
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python - <<'PY' || exit 1
import os, urllib.request
u = os.getenv("HEALTHCHECK_URL", "http://127.0.0.1:8000/healthz")
try:
urllib.request.urlopen(u, timeout=3)
except Exception:
raise SystemExit(1)
PY

ENTRYPOINT ["/entrypoint.sh"]
CMD ["gunicorn", "--workers", "4", "--threads", "2", "--timeout", "30", "--bind", "0.0.0.0:8000", "pluto.wsgi:application"]
