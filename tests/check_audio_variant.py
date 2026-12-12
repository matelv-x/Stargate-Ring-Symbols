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
patched = namespace["patch_browser_audio"](source, sys.argv[1])
if patched is None:
    raise SystemExit("unrecognized browser_audio.js")
assert patched == namespace["patch_browser_audio"](patched, sys.argv[1])
assert "RING_SYMBOLS_OUTGOING_AUDIO_SEQUENCE" in patched
assert "outgoingChevronLocked()" in patched
assert patched.index("window.__ringSymbolsOwnsOutgoingChevronSequence") < patched.index(
    "stopLoop('roll');\n    state.lastRollLocked"
)
if len(sys.argv) > 2 and sys.argv[2] == "--emit":
    sys.stdout.write(patched)
else:
    print(sys.argv[1], len(source), len(patched))
