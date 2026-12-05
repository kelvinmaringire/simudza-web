#!/bin/sh
set -e

echo "Starting simudza..."

python manage.py migrate --noinput

# Keep the Wagtail Site row pointing at the host this deployment is served on;
# migrations seed it as "localhost". Idempotent, so it is a no-op once correct.
echo "Pointing the default Wagtail site at ${WAGTAILADMIN_BASE_URL:-this host}..."
python manage.py set_default_site

echo "Collecting static files..."
python manage.py collectstatic --noinput

# Single worker: the box is memory-tight and every worker is a separate process.
if [ "$DJANGO_ENV" = "production" ]; then
    echo "Running Uvicorn (production)..."
    exec uvicorn simudza.asgi:application --host 0.0.0.0 --port "${PORT:-8000}"
else
    echo "Running Django runserver (development)..."
    exec python manage.py runserver "0.0.0.0:${PORT:-8000}"
fi
