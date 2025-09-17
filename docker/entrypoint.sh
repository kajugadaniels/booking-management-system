#!/usr/bin/env bash
set -euo pipefail

echo "Starting Pluto (DJANGO_ENV=${DJANGO_ENV:-development})"

# Ensure runtime dirs exist
mkdir -p /app/tmp /app/staticfiles /app/media

wait_for_db () {
    local host="$1" port="$2" name="$3"
    echo "Waiting for ${name} at ${host}:${port} ..."
    for i in {1..30}; do
        if nc -z "${host}" "${port}"; then
            echo "${name} is up."
            return 0
        fi
        sleep 2
    done
    echo "Timed out waiting for ${name}."
    return 1
}

# Prod: Postgres / Dev: MySQL
if [ "${DJANGO_ENV:-development}" = "production" ]; then
    if [ -n "${POSTGRES_HOST:-}" ] && [ -n "${POSTGRES_PORT:-}" ]; then
        wait_for_db "$POSTGRES_HOST" "$POSTGRES_PORT" "Postgres"
    fi
else
    if [ -n "${MYSQL_HOST:-}" ] && [ -n "${MYSQL_PORT:-}" ]; then
        wait_for_db "$MYSQL_HOST" "$MYSQL_PORT" "MySQL"
    fi
fi

# DB migrations & static
python manage.py migrate --noinput
python manage.py collectstatic --noinput

exec "$@"
