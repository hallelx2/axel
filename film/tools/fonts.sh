#!/usr/bin/env bash
# Refresh the film's fonts: static Google Sans 400/500/700 and Google Sans Code 400 from the Google Fonts CSS API.
# Both families are SIL Open Font License 1.1 (google/fonts: ofl/googlesans, ofl/googlesanscode), so they ship in
# film/media/, their licences in film/licences/ (fframes::include_media_dir! embeds film/media/ at compile time
# and refuses any file that is not media, so nothing else may live there).
set -euo pipefail
MEDIA="$(cd "$(dirname "$0")/../media" && pwd)"
get() { # get <family+name> <weight> <file>
  # A plain user agent gets TrueType URLs (a browser one gets WOFF2, which the renderer does not read).
  url=$(curl -fsS -A "axel-fonts" "https://fonts.googleapis.com/css2?family=$1:wght@$2" | grep -o 'https://[^)]*\.ttf' | head -1)
  curl -fsS -o "$MEDIA/$3" "$url" && echo "$3 <- $url"
}
get Google+Sans 400 GoogleSans-400.ttf
get Google+Sans 500 GoogleSans-500.ttf
get Google+Sans 700 GoogleSans-700.ttf
get Google+Sans+Code 400 GoogleSansCode-400.ttf
