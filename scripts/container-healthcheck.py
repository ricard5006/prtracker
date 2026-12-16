#!/usr/bin/env python
"""Healthcheck para los contenedores de PR Tracker.

Hace la petición interna a /health usando un Host permitido y simulando HTTPS,
para que funcione también con SECURE_SSL_REDIRECT activo en producción.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

raw_hosts = os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
hosts = [host.strip() for host in raw_hosts.split(",") if host.strip()]
host = hosts[0] if hosts else "localhost"

request = urllib.request.Request(
    "http://127.0.0.1:8000/health",
    headers={
        "Host": host,
        "X-Forwarded-Proto": "https",
    },
)

try:
    with urllib.request.urlopen(request, timeout=3) as response:
        payload = json.loads(response.read().decode("utf-8"))
except Exception as exc:
    print(f"Healthcheck falló: {exc}", file=sys.stderr)
    raise SystemExit(1) from exc

if payload.get("status") != "ok" or payload.get("database") != "ok":
    print(f"Healthcheck incorrecto: {payload}", file=sys.stderr)
    raise SystemExit(1)
