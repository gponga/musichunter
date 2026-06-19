#!/bin/bash
# Doble clic en este archivo para arrancar Tracklistify
set -e

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

# Comprobar que Docker está corriendo
if ! docker info &>/dev/null; then
  osascript -e 'display alert "Docker no está arrancado" message "Abre Docker Desktop y espera a que esté listo antes de abrir Tracklistify." as warning'
  exit 1
fi

# Comprobar que existe .env
if [ ! -f ".env" ]; then
  cp .env.example .env
  osascript -e 'display alert "Primera vez" message "Se ha creado el archivo .env con tus credenciales de Soulseek. Abre .env con un editor de texto, rellena SLSK_USERNAME y SLSK_PASSWORD, y vuelve a abrir Tracklistify." as warning'
  open -a TextEdit .env
  exit 0
fi

echo "▶ Arrancando Tracklistify..."
docker compose up -d --build

echo "⏳ Esperando a que la app esté lista..."
for i in $(seq 1 30); do
  if curl -sf http://localhost:8000 &>/dev/null; then
    break
  fi
  sleep 1
done

echo "✅ Listo — abriendo navegador"
open http://localhost:8000
