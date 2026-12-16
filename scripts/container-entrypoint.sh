#!/bin/sh
set -eu

echo "Esperando a PostgreSQL..."
python - <<'PY'
import os
import time

import psycopg

url = os.environ.get("DATABASE_URL")
if not url:
    raise SystemExit("DATABASE_URL no está definido")

for attempt in range(1, 61):
    try:
        with psycopg.connect(url, connect_timeout=3) as conn:
            conn.execute("SELECT 1")
        print("PostgreSQL disponible.", flush=True)
        break
    except Exception as exc:
        if attempt == 1:
            print(
                f"Esperando PostgreSQL... ({exc.__class__.__name__})",
                flush=True,
            )
        if attempt == 60:
            raise SystemExit(
                "No se pudo conectar a PostgreSQL tras 120 segundos."
            ) from exc
        time.sleep(2)
PY

echo "Aplicando migraciones..."
python manage.py migrate --noinput

echo "Recolectando archivos estáticos..."
python manage.py collectstatic --noinput

if [ "${SEED_DEMO:-0}" = "1" ] || [ "${SEED_DEMO:-0}" = "true" ] || [ "${SEED_DEMO:-0}" = "True" ]; then
    echo "Cargando datos demo..."
    python manage.py seed_demo --reset
fi

echo "Iniciando aplicación..."
exec "$@"
