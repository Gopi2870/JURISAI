#!/usr/bin/env bash
set -euo pipefail

echo "=========================================="
echo " JURISAI - Production Startup (Gunicorn)"
echo "=========================================="

if [ ! -f ".env" ]; then
  echo "ERROR: .env not found. Copy .env.example to .env first."
  exit 1
fi

python3 manage.py check-config
flask --app app db upgrade

exec gunicorn -c gunicorn.conf.py wsgi:application
