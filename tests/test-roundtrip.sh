#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FIXTURE_SOURCE="${1:?usage: test-roundtrip.sh FIXTURE_WEB_ROOT}"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/ring-symbols-roundtrip.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/web/retro/js"
cp "$FIXTURE_SOURCE/retro/dial.html" "$TMP/web/retro/dial.html"
cp "$FIXTURE_SOURCE/retro/dial9.html" "$TMP/web/retro/dial9.html"
cp "$FIXTURE_SOURCE/retro/js/dial.js" "$TMP/web/retro/js/dial.js"
python3 - "$TMP/web/retro/dial.html" "$TMP/web/retro/dial9.html" <<'PY'
from pathlib import Path
import sys
for raw in sys.argv[1:]:
    path = Path(raw)
    text = path.read_text(encoding="utf-8")
    text = text.replace(
        "</body>",
        '<script src="js/browser_audio.js?v=legacy-browser-cache"></script>\n</body>',
        1,
    )
    path.write_text(text, encoding="utf-8")
PY

mkdir -p "$TMP/original/retro/js"
cp "$TMP/web/retro/dial.html" "$TMP/original/retro/dial.html"
cp "$TMP/web/retro/dial9.html" "$TMP/original/retro/dial9.html"
cp "$TMP/web/retro/js/dial.js" "$TMP/original/retro/js/dial.js"

python3 - "$TMP/web/retro/js/dial.js" "$TMP/original/glyph-display.js" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text(encoding="utf-8")
start = source.index("function dial() {")
end = source.index("function lock(i) {", start)
Path(sys.argv[2]).write_text(source[start:end], encoding="utf-8")
PY

"$ROOT/apply-ring-symbols-upgrade.sh" "$TMP/web"
grep -q 'sg1-ring-segment' "$TMP/web/retro/dial.html"
grep -q 'transition-property: top, left, width, height' "$TMP/web/retro/dial.html"
grep -q 'top: clamp(-100px, 20.3vmin, 203px)' "$TMP/web/retro/dial.html"
grep -q 'transition-delay: 450ms' "$TMP/web/retro/dial.html"
grep -q 'transition-property: top, left, width, height' "$TMP/web/retro/dial9.html"
grep -q 'top: clamp(-100px, 20.3vmin, 203px)' "$TMP/web/retro/dial9.html"
grep -q 'transition-delay: 450ms' "$TMP/web/retro/dial9.html"
test "$(grep -c 'centerGlyphInRing(newGlyph)' "$TMP/web/retro/js/dial.js" || true)" -eq 0
python3 - "$TMP/web/retro/js/dial.js" "$TMP/installed-glyph-display.js" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text(encoding="utf-8")
start = source.index("function dial() {")
end = source.index("function lock(i) {", start)
Path(sys.argv[2]).write_text(source[start:end], encoding="utf-8")
PY
grep -q 'RING_SYMBOLS_OUTGOING_QUEUE_FIX_STATE_START' "$TMP/web/retro/js/dial.js"
grep -q 'completeChevronVisual(locked_chevrons)' "$TMP/web/retro/js/dial.js"
grep -q "notifyBrowserAudio('glyphLandedInBox')" "$TMP/web/retro/js/dial.js"
grep -q 'RING_SYMBOLS_OUTGOING_AUDIO_START' "$TMP/web/retro/js/dial.js"
test "$(grep -c "notifyBrowserAudio('glyphMoveStart')" "$TMP/web/retro/js/dial.js" || true)" -eq 1
test "$(grep -c 'setTimeout(dial, 300)' "$TMP/web/retro/js/dial.js" || true)" -eq 0
test "$(grep -c 'setTimeout(dial, 1300)' "$TMP/web/retro/js/dial.js" || true)" -eq 0

# Simulate an update from an older Ring Symbols state that did not yet track
# the optional browser-audio file. The new installer must adopt that file,
# patch it once, and restore its exact pre-update contents on uninstall.
cp "$ROOT/tests/fixtures/browser_audio.js" "$TMP/web/retro/js/browser_audio.js"
cp "$TMP/web/retro/js/browser_audio.js" "$TMP/original/retro/js/browser_audio.js"
"$ROOT/apply-ring-symbols-upgrade.sh" "$TMP/web"
grep -q 'RING_SYMBOLS_OUTGOING_AUDIO_SEQUENCE' "$TMP/web/retro/js/browser_audio.js"
grep -q 'outgoingChevronLocked()' "$TMP/web/retro/js/browser_audio.js"
grep -q 'js/browser_audio.js?v=ring-symbols-audio-' "$TMP/web/retro/dial.html"
grep -q 'js/browser_audio.js?v=ring-symbols-audio-' "$TMP/web/retro/dial9.html"
"$ROOT/restore.sh" "$TMP/web"

cmp "$TMP/original/retro/dial.html" "$TMP/web/retro/dial.html"
cmp "$TMP/original/retro/dial9.html" "$TMP/web/retro/dial9.html"
cmp "$TMP/original/retro/js/dial.js" "$TMP/web/retro/js/dial.js"
cmp "$TMP/original/retro/js/browser_audio.js" "$TMP/web/retro/js/browser_audio.js"
test ! -e "$TMP/web/.stargate-ring-symbols-addon"

"$ROOT/apply-ring-symbols-upgrade.sh" "$TMP/web"
printf '\n// unrelated later change\nfunction shouldDisplayIncomingGlyphs() {}\n' >> "$TMP/web/retro/js/dial.js"
cp "$TMP/web/retro/dial.html" "$TMP/before-refusal-dial.html"
cp "$TMP/web/retro/dial9.html" "$TMP/before-refusal-dial9.html"
cp "$TMP/web/retro/js/dial.js" "$TMP/before-refusal-dial.js"
if REFUSAL_OUTPUT=$("$ROOT/restore.sh" "$TMP/web" 2>&1); then
  echo "ERROR: uninstall accepted an unrelated later change" >&2
  exit 1
fi
printf '%s\n' "$REFUSAL_OUTPUT" | grep -q 'uninstall Retro Visuals first'
printf '%s\n' "$REFUSAL_OUTPUT" | grep -q 'No file was overwritten'
cmp "$TMP/before-refusal-dial.html" "$TMP/web/retro/dial.html"
cmp "$TMP/before-refusal-dial9.html" "$TMP/web/retro/dial9.html"
cmp "$TMP/before-refusal-dial.js" "$TMP/web/retro/js/dial.js"

# An installation made by the previous release has no state directory. The
# latest uninstaller must select a verified clean pre-install snapshot instead
# of trying to subtract code that may already belong to the base page.
mkdir -p "$TMP/legacy/web/retro/js" "$TMP/legacy/original/retro/js"
cp "$FIXTURE_SOURCE/retro/dial.html" "$TMP/legacy/web/retro/dial.html"
cp "$FIXTURE_SOURCE/retro/dial9.html" "$TMP/legacy/web/retro/dial9.html"
cp "$FIXTURE_SOURCE/retro/js/dial.js" "$TMP/legacy/web/retro/js/dial.js"
cp "$TMP/legacy/web/retro/dial.html" "$TMP/legacy/original/retro/dial.html"
cp "$TMP/legacy/web/retro/dial9.html" "$TMP/legacy/original/retro/dial9.html"
cp "$TMP/legacy/web/retro/js/dial.js" "$TMP/legacy/original/retro/js/dial.js"
"$ROOT/apply-ring-symbols-upgrade.sh" "$TMP/legacy/web"
rm -rf "$TMP/legacy/web/.stargate-ring-symbols-addon"
"$ROOT/restore.sh" "$TMP/legacy/web"
cmp "$TMP/legacy/original/retro/dial.html" "$TMP/legacy/web/retro/dial.html"
cmp "$TMP/legacy/original/retro/dial9.html" "$TMP/legacy/web/retro/dial9.html"
cmp "$TMP/legacy/original/retro/js/dial.js" "$TMP/legacy/web/retro/js/dial.js"

echo "Ring Symbols exact round-trip and refusal tests: PASS"
