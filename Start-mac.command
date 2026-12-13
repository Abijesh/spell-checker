#!/bin/bash
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then echo 'Run Install-mac.command first.'; exit 1; fi
exec .venv/bin/python src/mac_app.py
