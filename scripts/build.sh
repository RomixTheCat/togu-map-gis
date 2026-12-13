#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

mkdir -p build
tmp=$(mktemp -d build/.geojson.XXXXXX)
trap 'rm -rf "$tmp"' EXIT

for layer in building corridors doors rooms stairs; do
    ogr2ogr -f GeoJSON -preserve_fid "$tmp/$layer.geojson" togu.gpkg "$layer"
done

ogr2ogr -f GeoJSON /vsistdout/ togu.gpkg -dialect SQLite -sql @scripts/doors_connections.sql |
    python3 -c '
import json
import sys

rows = [feature["properties"] for feature in json.load(sys.stdin)["features"]]
json.dump(rows, sys.stdout, indent=2)
print()
' > "$tmp/doors_connections.json"

python3 scripts/navigation.py "$tmp"

mv "$tmp"/*.geojson "$tmp/doors_connections.json" build/
