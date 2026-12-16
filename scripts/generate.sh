#!/usr/bin/env bash
# Generates src/ExponentialCMS.Client.FSharp/Generated/ from schema/exponential-core.openapi.json (scripts/generate.py).
# Never edit the generated files: change the generator and run this again.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 scripts/generate.py
