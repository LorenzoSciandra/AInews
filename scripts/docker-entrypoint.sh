#!/bin/sh
# Avvio dei servizi nel container: web (con migrazioni e registro), worker, scheduler.
set -eu
case "${1:-web}" in
  web)
    python manage.py migrate --noinput
    python manage.py bootstrap
    exec gunicorn ainews.wsgi:application --bind 0.0.0.0:8000 --workers "${WEB_WORKERS:-2}" \
      --access-logfile - --graceful-timeout 10
    ;;
  worker) exec python manage.py run_worker ;;
  scheduler) exec python manage.py run_scheduler ;;
  *) exec "$@" ;;
esac
