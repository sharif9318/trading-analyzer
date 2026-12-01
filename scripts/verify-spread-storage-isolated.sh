#!/usr/bin/env bash
set -euo pipefail

# This starts a separate, short-lived database container; it never connects to
# the project's existing PostgreSQL container or volume.
repo_dir="$(cd "$(dirname "$0")/.." && pwd)"
test_container="ta-spread-storage-test-$$-${RANDOM}"
test_password='disposable-local-test-only'
started=0

docker image inspect postgres:17-alpine >/dev/null 2>&1 || {
  printf '%s\n' 'The local postgres:17-alpine image is required. No image was downloaded.' >&2
  exit 1
}
cleanup() {
  if [ "$started" = 1 ]; then
    docker rm -f "$test_container" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

docker run --pull=never --rm -d --name "$test_container" \
  -e POSTGRES_USER=ta_test \
  -e POSTGRES_DB=ta_spread_storage_test \
  -e "POSTGRES_PASSWORD=$test_password" \
  -p 127.0.0.1::5432 postgres:17-alpine >/dev/null
started=1

test_port="$(docker port "$test_container" 5432/tcp)"
test_port="${test_port##*:}"
case "$test_port" in ''|*[!0-9]*) printf '%s\n' 'Could not determine disposable database port.' >&2; exit 1 ;; esac

ready=0
for _ in {1..30}; do
  if docker exec "$test_container" pg_isready -h 127.0.0.1 -U ta_test -d ta_spread_storage_test >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 1
done
if [ "$ready" != 1 ]; then
  printf '%s\n' 'Disposable PostgreSQL container did not become ready.' >&2
  exit 1
fi

cd "$repo_dir"
SPREAD_STORAGE_TEST_CONFIRM='DISPOSABLE_ONLY' \
SPREAD_STORAGE_TEST_DATABASE_URL="postgresql://ta_test:${test_password}@127.0.0.1:${test_port}/ta_spread_storage_test" \
  node scripts/verify-spread-storage.cjs
