#!/usr/bin/env bash
# Renders the X article's cover with headless Chromium (sandbox on) and copies it into the vault.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
CHROME="${CHROME:-$(command -v chromium || command -v google-chrome-stable)}"
VAULT="$HOME/obsidian/blogs/draft/assets"
"$CHROME" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=1 --window-size=2000,800 \
  --virtual-time-budget=6000 --screenshot="$DIR/00-thumbnail-5x2.png" "file://$DIR/00-thumbnail-5x2.html" >/dev/null 2>&1
cp -f "$DIR/00-thumbnail-5x2.png" "$VAULT/keynote-film-00-thumbnail-5x2.png"
