#!/usr/bin/env bash
set -euo pipefail

PASTA_DOS_CLONES="${PASTA_DOS_CLONES:?diga a pasta do computador onde ficam os clones do OpenCleanCode}"

docker rm -f opencleancode >/dev/null 2>&1 || true

docker run -d --name opencleancode --restart unless-stopped \
  -p 3003:3003 \
  -e LOCAL_CLONED_REPOSITORIES_ROOT=/opencleancode/local_clones \
  -e CODESCENE_DB_PATH=/opencleancode/opencleancode \
  -e CODESCENE_ANALYSIS_RESULTS_ROOT=/codescene/analysis \
  -e CODESCENE_CLONED_REPOSITORIES_ROOT=/opencleancode/repos \
  -e LANG=C.UTF-8 \
  -e CODE_COVERAGE_ROOT_PATH=/code-coverage-data \
  -e CODESCENE_IN_DOCKER=true \
  -e CODESCENE_CODE_COVERAGE_DATA_DIR=/opencleancode/code-coverage-data \
  -e JFR__DUMPS_DIR=/opencleancode/diagnostics/jfr-dumps \
  -e LANGUAGE=C.UTF-8 -e LC_ALL=C.UTF-8 -e LC_CTYPE=C.UTF-8 \
  -e HOST_CLONED_REPOSITORIES_ROOT="$PASTA_DOS_CLONES" \
  -e DIAGNOSTICS_DIR=/opencleancode/diagnostics \
  -e CODESCENE_TIMEZONE=UTC \
  -e FEATURE_FLAGS__GOOGLE_REPO_PROJECTS=false \
  -v opencleancode:/opencleancode \
  -v /opt/occ-personalizacoes:/opt/opencleancode/personalizacoes:ro \
  -v /var/lib/docker/volumes/opencleancode/_data/analysis:/codescene/analysis \
  -v codescene:/codescene \
  -v code-coverage-data:/code-coverage-data \
  -v "$PASTA_DOS_CLONES":/opencleancode/local_clones \
  -v /tmp/cs-run/install_log:/opencleancode/install_log \
  opencleancode:7.5.20
