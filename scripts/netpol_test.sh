#!/usr/bin/env bash
# Prove the NetworkPolicies work (Z24): short-lived curl pods with different labels
# try to reach the internet and in-cluster services. Prints PASS/FAIL per rule and
# exits non-zero if any rule is broken.
#
#   bash scripts/netpol_test.sh
set -uo pipefail

CTX=kind-gonogo
NS=idea-validator
IMAGE=curlimages/curl:8.10.1
k() { kubectl --context "$CTX" "$@"; }
failures=0

# probe <label> <url> -> "ok", "blocked", or "error" (the probe pod itself did not run).
# The pod prints curl's exit code, so a pod that never starts (for example a slow image
# download) is never mistaken for a blocked connection.
probe() {
  local label="$1" url="$2" name out
  name="netpol-$(echo "$label" | tr -c 'a-z0-9' '-')$RANDOM"
  out="$(k -n "$NS" run "$name" --image="$IMAGE" --restart=Never --rm -i --quiet \
    --pod-running-timeout=5m --labels="app=${label}" --command -- \
    sh -c "curl -sS -o /dev/null --max-time 8 '$url'; echo CURL_EXIT=\$?" 2>/dev/null)"
  case "$out" in
    *CURL_EXIT=0*) echo ok ;;
    *CURL_EXIT=*) echo blocked ;;
    *) echo error ;;
  esac
}

# A flaky network can only make a probe look "blocked", never "ok", so checks that
# expect "ok" are retried; a single success is proof the path is open.
check() {
  local description="$1" label="$2" url="$3" want="$4" got tries=1
  [[ "$want" == ok ]] && tries=3
  for _ in $(seq "$tries"); do
    got="$(probe "$label" "$url")"
    [[ "$got" == ok ]] && break
  done
  if [[ "$got" == "$want" ]]; then
    printf 'PASS  %-58s %s\n' "$description" "$got"
  else
    printf 'FAIL  %-58s got %s, want %s\n' "$description" "$got" "$want"
    failures=$((failures + 1))
  fi
}

echo "NetworkPolicy test (namespace $NS)"
# Pull the probe image once up front, so a slow download cannot look like a block.
if ! k -n "$NS" run netpol-warmup --image="$IMAGE" --restart=Never --rm -i --quiet \
    --pod-running-timeout=10m --command -- true >/dev/null 2>&1; then
  echo "error: could not start the probe image $IMAGE"
  exit 2
fi

# Control: the internet must be reachable from the cluster at all (via the tools pod),
# otherwise an "internet blocked" result would prove nothing about the policies.
internet=no
for _ in 1 2 3; do
  [[ "$(probe tools https://example.com)" == ok ]] && { internet=yes; break; }
done
if [[ "$internet" == yes ]]; then
  printf 'PASS  %-58s %s\n' "tools pod (M5) -> https://example.com (internet)" ok
  check "agent pod -> https://example.com (internet)"      netpol-probe https://example.com blocked
  check "ui pod -> https://example.com (internet)"         ui           https://example.com blocked
else
  printf 'FAIL  %-58s %s\n' "tools pod (M5) -> https://example.com (internet)" \
    "cannot reach the internet; internet rules not judged"
  failures=$((failures + 1))
fi
check "agent pod -> gateway (in namespace)"                netpol-probe http://gateway:8000/health ok
check "ui pod -> gateway"                                  ui           http://gateway:8000/health ok
check "ui pod -> orchestrator (internal service)"          ui           http://orchestrator:8000/health blocked

if [[ $failures -gt 0 ]]; then
  echo "$failures rule(s) broken"
  exit 1
fi
echo "all rules hold"
