#!/bin/sh
set -e

echo "=========================================="
echo "  Starting MEMO Production Container     "
echo "=========================================="

if [ "${MEMO_PROCESS:-web}" = "notifications" ]; then
    exec python manage.py process_order_notifications
fi

# Populate initial media files if media volume is empty
if [ -d "/app/seed_media" ] && [ -z "$(ls -A /app/media 2>/dev/null)" ]; then
    echo "==> Populating initial media files into persistent volume..."
    cp -r /app/seed_media/* /app/media/ 2>/dev/null || true
fi

# Apply database migrations
echo "==> Running database migrations..."
python manage.py migrate --noinput

# Collect static files into staticfiles directory
echo "==> Collecting static assets..."
python manage.py collectstatic --noinput

# Configure Gunicorn workers
WORKERS=${GUNICORN_WORKERS:-3}
THREADS=${GUNICORN_THREADS:-2}
TIMEOUT=${GUNICORN_TIMEOUT:-60}

echo "==> Starting Gunicorn (Workers: $WORKERS, Threads: $THREADS, Timeout: ${TIMEOUT}s)..."
exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers "$WORKERS" \
    --threads "$THREADS" \
    --timeout "$TIMEOUT" \
    --access-logfile - \
    --error-logfile -
