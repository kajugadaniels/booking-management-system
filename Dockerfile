# ---- Runtime image ----
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System deps:
# - default-libmysqlclient-dev + pkg-config -> builds `mysqlclient`
# - libpq-dev -> builds `psycopg2`
# - image libs -> builds Pillow cleanly
# - curl -> HEALTHCHECK
# - netcat-openbsd -> DB wait in entrypoint
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential gcc pkg-config \
    default-libmysqlclient-dev \
    libpq-dev \
    libjpeg62-turbo-dev zlib1g-dev libwebp-dev libfreetype6-dev liblcms2-dev libopenjp2-7-dev \
    netcat-openbsd curl \
    && rm -rf /var/lib/apt/lists/*

# Dependencies first (better caching)
COPY requirements.txt /app/requirements.txt
RUN pip install --upgrade pip setuptools wheel \
    && pip install -r requirements.txt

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
    CMD sh -c 'curl -fsS "${HEALTHCHECK_URL:-http://127.0.0.1:8000/healthz}" >/dev/null || exit 1'

ENTRYPOINT ["/entrypoint.sh"]
CMD ["gunicorn", "--workers", "4", "--threads", "2", "--timeout", "30", "--bind", "0.0.0.0:8000", "pluto.wsgi:application"]
