#!/bin/sh
# Runs at container start (nginx image hook): writes config.js from the environment, so one
# image works everywhere and no API address is baked into the build.
set -eu
API_BASE_URL="${API_BASE_URL:-/api}"
# Only URL characters: a value cannot break out of the JavaScript string.
case "$API_BASE_URL" in
  *[!A-Za-z0-9/:._-]*) echo "API_BASE_URL has characters that are not allowed" >&2; exit 1 ;;
esac
printf 'window.__GONOGO_CONFIG__ = { apiBaseUrl: "%s" };\n' "$API_BASE_URL" \
  > /tmp/config.js
# Written to /tmp, never into the web root: the image stays read-only
# (readOnlyRootFilesystem; mount an emptyDir at /tmp) and nginx serves it from there.
