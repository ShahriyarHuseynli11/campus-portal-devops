#!/usr/bin/env bash
set -euo pipefail

# Continuous availability monitor for Objective 7 (v1.1 zero-downtime rolling update)
# Usage: ./scripts/zero-downtime-check.sh http://192.168.56.10:30080

PORTAL_URL="${1:-http://127.0.0.1:30080}"
INTERVAL="${INTERVAL:-0.5}"
TOTAL=0
SUCCESS=0
FAILED=0

trap 'echo ""; echo "=== AVAILABILITY REPORT ==="; echo "Total requests : $TOTAL"; echo "Succeeded (200): $SUCCESS"; echo "Failed         : $FAILED"; if [ "$TOTAL" -gt 0 ]; then awk "BEGIN {printf \"Availability   : %.2f%%\n\", ($SUCCESS/$TOTAL)*100}"; fi; exit 0' INT TERM

echo "Polling ${PORTAL_URL}/api/info every ${INTERVAL}s (Press Ctrl+C to stop and print summary)..."
echo "TIME     | HTTP | VERSION  | BACKEND POD"
echo "---------+------+----------+----------------------------------"

while true; do
  TOTAL=$((TOTAL + 1))
  TS="$(date +%H:%M:%S)"
  RESP="$(curl -sS -m 3 -w "\n%{http_code}" "${PORTAL_URL}/api/info" 2>/dev/null || echo -e "\n000")"
  CODE="$(echo "$RESP" | tail -n1)"
  BODY="$(echo "$RESP" | sed '$d')"

  if [ "$CODE" = "200" ]; then
    SUCCESS=$((SUCCESS + 1))
    VER="$(echo "$BODY" | sed -n 's/.*"app_version":"\([^"]*\)".*/\1/p')"
    POD="$(echo "$BODY" | sed -n 's/.*"pod_name":"\([^"]*\)".*/\1/p')"
    printf "%s | %s  | %-8s | %s\n" "$TS" "$CODE" "${VER:-?}" "${POD:-?}"
  else
    FAILED=$((FAILED + 1))
    printf "%s | %s  | ERROR    | Request failed!\n" "$TS" "$CODE"
  fi
  sleep "$INTERVAL"
done
