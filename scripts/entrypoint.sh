#!/bin/sh
# Titik masuk kontainer web: migrasi, berkas statis, seed (opsional), lalu server lokal.
set -e
python manage.py migrate --noinput
python manage.py collectstatic --noinput
if [ "${SEED_ON_START:-0}" = "1" ]; then
  python manage.py seed_demo --seed 42
fi
exec python manage.py runserver 0.0.0.0:8000
