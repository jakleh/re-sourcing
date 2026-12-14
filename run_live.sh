#!/usr/bin/env bash
# One command, about two minutes on a laptop: live public-data pull -> radar.duckdb -> deliverables -> verification gate.
#   ./run_live.sh
# Needs python3 (3.9+) and internet access to data.cityofnewyork.us, data.ny.gov and geosearch.planninglabs.nyc.
# Makes at most 150 polite HTTP calls (0.2 s apart, backoff on 429/5xx). No API keys, no LLM calls.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
[ -d .venv ] || "$PY" -m venv .venv
# shellcheck disable=SC1091
. .venv/bin/activate
pip install -q --disable-pip-version-check -r requirements.txt
echo "== 1/3 live pipeline (pre-flight schema check runs first) =="
python pipeline.py --mode live
echo "== 2/3 deliverables =="
python outputs.py
echo "== 3/3 verification gate =="
status=0
python verify.py --paste-into-brief || status=$?
if [ "$(uname)" = "Darwin" ]; then open report.html; fi
echo "Done. Open MORNING_BRIEF.md and report.html (verify exit code: $status)."
exit "$status"
