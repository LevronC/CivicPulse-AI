#!/usr/bin/env bash
set -euo pipefail
: "${CIVICPULSE_API_URL:?Set CIVICPULSE_API_URL}"
: "${CIVICPULSE_API_KEY:?Set CIVICPULSE_API_KEY}"
base="${CIVICPULSE_API_URL%/}"
[[ "$base" == https://* ]] || { echo 'API URL must use HTTPS' >&2; exit 1; }
[[ "$CIVICPULSE_API_KEY" != dev-api-key ]] || { echo 'Use a production API key' >&2; exit 1; }
call() {
  curl --fail --silent --show-error --connect-timeout 10 --max-time 55 \
    -X POST -H "x-api-key: ${CIVICPULSE_API_KEY}" "${base}/$1"
}
check() {
  jq -e '(.failed // 0) == 0 and (.partial // 0) == 0 and (.has_more | type == "boolean")' <<< "$1" >/dev/null
}
source_index=0
finished=false
for ((batch=0; batch<200; batch++)); do
  response=$(call "ingest?limit=25&source_index=${source_index}")
  check "$response"
  echo "ingest source=${source_index} batch=${batch}: ${response}"
  if [[ $(jq -r '.has_more' <<< "$response") == false ]]; then
    next=$(jq -r '.next_source' <<< "$response")
    if [[ "$next" == null ]]; then finished=true; break; fi
    source_index="$next"
  fi
done
[[ "$finished" == true ]] || { echo 'Ingest batch budget exhausted' >&2; exit 1; }
for step in enrich events/rebuild; do
  finished=false
  for ((batch=0; batch<200; batch++)); do
    response=$(call "${step}?limit=5")
    check "$response"
    echo "${step} batch=${batch}: ${response}"
    if [[ $(jq -r '.has_more' <<< "$response") == false ]]; then finished=true; break; fi
  done
  [[ "$finished" == true ]] || { echo "${step} batch budget exhausted" >&2; exit 1; }
done
response=$(curl --fail --silent --show-error --connect-timeout 10 --max-time 55 "${base}/events?limit=1")
total=$(jq -er '.total | numbers' <<< "$response")
echo "Final /events total: ${total}"
[[ "$total" -gt 0 ]] || { echo 'Refresh completed but the event feed is empty' >&2; exit 1; }
