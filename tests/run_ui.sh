#!/usr/bin/env bash
# Start the control room on a spare port, run the browser check, stop it.
cd "$(dirname "$0")/.."; PY=${PY:-python3}; PORT=${PORT:-5193}
$PY triage.py $PORT > /tmp/harbor-desk.log 2>&1 & pid=$!; sleep 2
node tests/ui_check.mjs http://127.0.0.1:$PORT/; rc=$?; kill $pid; exit $rc
