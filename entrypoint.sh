#!/bin/sh
set -e

echo "========== RUNNING DATABASE MIGRATIONS =========="
python manage.py migrate --noinput

echo "========== COLLECTING STATIC FILES =========="
python manage.py collectstatic --noinput

echo "========== STARTING GUNICORN =========="
exec gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PORT:-8000}" \
    --workers 3 \
    --timeout 60
