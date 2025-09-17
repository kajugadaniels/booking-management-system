# ---- Runtime image (non-slim for wheel compatibility) ----
FROM python:3.12-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Runtime libs (no compilers) for wheels:
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    libjpeg62-turbo zlib1g libwebp7 libfreetype6 liblcms2-2 libopenjp2-7 \
    netcat-openbsd curl \
    && rm -rf /var/lib/apt/lists/*

# Create the app user (do this while still root)
RUN groupadd -g 10001 appuser \
    && useradd -u 10001 -g appuser -m -s /usr/sbin/nologin appuser

# Install prod dependencies (force wheels; never build from source)
COPY requirements/ /app/requirements/
RUN python -m pip install --upgrade pip setuptools wheel \
    && pip install --only-binary=:all: --prefer-binary \
    -r /app/requirements/prod.txt \
    -c /app/requirements/constraints.txt

# Copy entrypoint while we are root (writing to /usr/local/bin)
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod 755 /usr/local/bin/entrypoint.sh

# Copy app code and assign ownership in one layer
COPY --chown=appuser:appuser . /app

# Switch to non-root from here on
USER appuser

EXPOSE 8000

# Healthcheck
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD sh -c 'curl -fsS "${HEALTHCHECK_URL:-http://127.0.0.1:8000/healthz}" >/dev/null || exit 1'

ENTRYPOINT ["entrypoint.sh"]
CMD ["gunicorn", "--workers", "4", "--threads", "2", "--timeout", "30", "--bind", "0.0.0.0:8000", "pluto.wsgi:application"]
