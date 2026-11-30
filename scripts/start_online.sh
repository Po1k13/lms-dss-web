#!/bin/sh
# Titik masuk di hosting online: migrasi, data demo sintetis (aman diulang), lalu gunicorn.
# Berkas statis sudah dikumpulkan pada tahap build.
set -e
python manage.py migrate --noinput
python manage.py seed_demo --seed 42
exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-10000}" --workers 2 --timeout 120
