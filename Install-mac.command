#!/bin/bash
set -e
cd "$(dirname "$0")"
command -v python3.12 >/dev/null || { echo 'Install Python 3.12 from https://www.python.org/downloads/macos/'; exit 1; }
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-mac.txt
echo 'Installed. Run Start-mac.command.'
