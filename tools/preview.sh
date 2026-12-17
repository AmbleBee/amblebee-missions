#!/usr/bin/env bash
# Builds the site the same way GitHub does and serves it at http://localhost:8811
#   bash tools/preview.sh
# Nothing goes to the live AmbleBee Intake from the preview: its pages are built with INTAKE=off, so forms, counts and
# profiles stay on this computer (and say the intake isn't answering). To try them against an Intake running on your
# computer:  INTAKE=http://127.0.0.1:8000 bash tools/preview.sh   (that Intake needs ALLOWED_ORIGINS=http://localhost:8811)
set -euo pipefail
cd "$(dirname "$0")/.."
python3 tools/check_missions.py
python3 tools/check_contrast.py
rm -rf _site && cp -r site _site
python3 tools/build_catalog.py --out _site/catalog.json
python3 tools/build_icons.py --out _site/icons.json
python3 tools/build_pages.py --out _site --intake "${INTAKE:-off}"
cp data/zips.json data/cities.json _site/
if python3 -c "import playwright" 2>/dev/null; then python3 tools/build_cards.py --out _site
else echo "Skipping share cards (they need Playwright, see README.md)"; rm -f _site/cards/cards.json; fi
[ -f tools/build_roadmap.py ] && python3 tools/build_roadmap.py --out _site/roadmap.json
python3 tools/serve.py 8811 _site   # like GitHub Pages: unknown addresses get 404.html (Field notes posts need that)
