import hashlib
from pathlib import Path
import re
import sys


root = Path(__file__).resolve().parents[1]
installer = (root / "install_overlay.py").read_text(encoding="utf-8")
start = installer.index("def install_browser_audio(")
end = installer.index("\ndef remove_html(", start)
namespace = {
    "re": re,
    "fail": lambda message: (_ for _ in ()).throw(SystemExit(message)),
}
exec(installer[start:end], namespace)

source = sys.stdin.read()
patched = namespace["patch_outgoing_queue"](source, sys.argv[1])
again = namespace["patch_outgoing_queue"](patched, sys.argv[1])

assert patched == again
assert "updateDestination(bufferChange)" not in patched
assert patched.count("RING_SYMBOLS_OUTGOING_QUEUE_FIX_STATE_START") == 1
assert patched.count("RING_SYMBOLS_OUTGOING_QUEUE_FIX_TIMER_START") == 1
assert patched.count("completeChevronVisual(locked_chevrons)") == 1
assert "shouldDisplayIncomingGlyphs()" in patched
assert "RETRO_VISUALS_INCOMING_GLYPH_DELAY" in patched
assert patched.count("notifyBrowserAudio('glyphMoveStart')") == 1
assert "RING_SYMBOLS_OUTGOING_AUDIO_START" in patched
assert patched.index("appendTarget.append(newGlyph);") < patched.index(
    "notifyBrowserAudio('glyphMoveStart')"
)
dial_start = patched.index("function dial() {")
display_start = patched.index("function displayGlyph() {")
assert "glyphMoveStart" not in patched[dial_start:display_start]

if len(sys.argv) > 2 and sys.argv[2] == "--emit":
    sys.stdout.write(patched)
else:
    print(
        sys.argv[1],
        len(source),
        len(patched),
        hashlib.sha256(patched.encode()).hexdigest(),
    )
