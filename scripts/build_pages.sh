#!/usr/bin/env bash
# Regenerate the GitHub Pages reports in docs/ from the committed real captures.
set -euo pipefail
cd "$(dirname "$0")/.."
HW="${HW:-hangwatch}"
"$HW" analyze samples/incident_bugs --offline --html docs/report.html >/dev/null || true
"$HW" analyze samples/incident_inversion --offline --html docs/inversion.html >/dev/null || true
"$HW" analyze samples/incident_orphan --offline --html docs/orphan.html >/dev/null || true
"$HW" analyze samples/incident_hostage --offline --html docs/hostage.html >/dev/null || true
"$HW" analyze samples/incident_system_hostage --offline --html docs/system_hostage.html >/dev/null || true
"$HW" verify samples/incident_bugs samples/incident_fixed --html docs/verify.html >/dev/null
"$HW" verify samples/incident_inversion samples/incident_inversion_fixed --html docs/verify_inversion.html >/dev/null
"$HW" verify samples/incident_orphan samples/incident_orphan_fixed --html docs/verify_orphan.html >/dev/null
"$HW" verify samples/incident_hostage samples/incident_hostage_fixed --html docs/verify_hostage.html >/dev/null
echo "docs/*.html regenerated"
