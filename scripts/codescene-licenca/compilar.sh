#!/usr/bin/env bash
set -euo pipefail
APP_JAR="${1:?uso: compilar.sh <app.jar> [saida]}"
SAIDA="${2:-out}"
mkdir -p "$SAIDA"
javac -nowarn -cp "$APP_JAR" -d "$SAIDA" "$(dirname "$0")"/*.java
