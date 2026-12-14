#!/usr/bin/env bash
# Serve the Siterip v2 build locally: http://127.0.0.1:8081
set -euo pipefail
cd "$(dirname "$0")/dist"
echo "Siterip v2 - http://127.0.0.1:8081  (Ctrl+C to stop)"
exec python3 -m http.server 8081 --bind 127.0.0.1
