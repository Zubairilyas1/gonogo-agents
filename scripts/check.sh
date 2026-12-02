#!/usr/bin/env bash
# Run lint, type checks and tests the same way locally and in CI.
#
#   scripts/check.sh            # everything
#   scripts/check.sh lint       # ruff only
#   scripts/check.sh types      # mypy only
#   scripts/check.sh tests      # pytest only
#
# Each service imports its own code as `src.*`, so mypy and pytest run inside
# one package folder at a time; running them over the whole repo at once would
# mix up the different `src` packages.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
STEP="${1:-all}"

# Shared libraries (always type-checked with --strict). Only real packages count:
# switching branches can leave a folder holding nothing but ignored caches.
LIBS=()
for dir in libs/*/; do
  [[ -f "$dir/pyproject.toml" ]] && LIBS+=("$dir")
done
# Services and jobs with Python code. The UI is TypeScript and has its own checks.
SERVICES=()
for dir in services/*/ jobs/*/; do
  [[ -d "$dir/src" && -f "$dir/requirements.in" ]] && SERVICES+=("$dir")
done
# Services type-checked with --strict (work plan S01).
STRICT_SERVICES=("services/verdict/")

is_strict() {
  local svc
  for svc in "${STRICT_SERVICES[@]}"; do [[ "$svc" == "$1" ]] && return 0; done
  return 1
}

run_lint() {
  echo "== ruff"
  ruff check .
}

run_types() {
  local pkg flags
  for pkg in "${LIBS[@]}"; do
    echo "== mypy --strict $pkg"
    (cd "$pkg" && mypy --strict src tests)
  done
  for pkg in "${SERVICES[@]}"; do
    flags=()
    is_strict "$pkg" && flags+=(--strict)
    echo "== mypy ${flags[*]:-} $pkg"
    (cd "$pkg" && mypy "${flags[@]}" src tests)
  done
}

run_tests() {
  local pkg
  for pkg in "${LIBS[@]}" "${SERVICES[@]}"; do
    [[ -d "$pkg/tests" ]] || continue
    echo "== pytest $pkg"
    (cd "$pkg" && python -m pytest)
  done
}

case "$STEP" in
  lint) run_lint ;;
  types) run_types ;;
  tests) run_tests ;;
  all) run_lint; run_types; run_tests ;;
  *) echo "unknown step: $STEP (use lint, types, tests or all)" >&2; exit 2 ;;
esac
echo "== $STEP: ok"
