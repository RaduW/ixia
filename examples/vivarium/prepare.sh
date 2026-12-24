#!/bin/sh
# Before the talk: puts the tour study into Vivarium and sends mock-smarty some traffic, so the event slides
# have something to show (Vivarium keeps events in memory: run this again after restarting it).
#   examples/vivarium/prepare.sh            the study and the traffic
#   examples/vivarium/prepare.sh --study    only the study
set -eu
here=$(cd "$(dirname "$0")" && pwd)
studies=${VIVARIUM_STUDIES__DIRECTORY:-$HOME/.vivarium/studies}

mkdir -p "$studies/vivarium-tour.study"
cp -R "$here/study/vivarium-tour.study/"* "$studies/vivarium-tour.study/"
echo "study: $studies/vivarium-tour.study"
[ "${1:-}" = "--study" ] && exit 0

# through Mycelium's listeners, so the calls show up as events
claims=http://127.0.0.1:18081 documents=http://127.0.0.1:18082
policy=$(curl -fsS "$claims/api/claims?size=1" | python3 -c 'import json,sys; print(json.load(sys.stdin)["items"][0]["policyNumber"])')
claim=$(curl -fsS "$claims/api/claims" -H 'Content-Type: application/json' \
  -d "{\"policyNumber\": \"$policy\", \"lossDate\": \"2026-12-01\", \"description\": \"Water damage in the kitchen\", \"estimatedAmount\": 1200}" |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["claimNumber"])')
for doc in POLICE_REPORT:police-report.txt INVOICE:plumber-invoice.txt PHOTO:kitchen.txt; do
  echo "Water damage in the kitchen: ${doc#*:}" |
    curl -fsS -o /dev/null "$documents/api/claims/$claim/documents" \
      -F "documentType=${doc%%:*}" -F uploadedBy=vivarium-tour -F "file=@-;filename=${doc#*:};type=text/plain"
done
echo "traffic: claim $claim with three documents"
