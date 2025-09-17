# ---- Runtime image (non-slim for better wheel compatibility) ----
FROM python:3.12-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Runtime libs only (no compilers)
# - libpq5: psycopg2-binary runtime
# - image libs: Pillow/reportlab runtime codecs
# - curl: HEALTHCHECK, nc: entrypoint wait
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    libjpeg62-turbo zlib1g libwebp7 libfreetype6 liblcms2-2 libopenjp2-7 \
    netcat-openbsd curl \
    && rm -rf /var/lib/apt/lists/*

# Install prod dependencies (force wheels; never build from source)
COPY requirements/ /app/requirements/
RUN python -m pip install --upgrade pip setuptools wheel \
    && pip install --only-binary=:all: --prefer-binary \
    -r /app/requirements/prod.txt \
    -c /app/requirements/constraints.txt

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
