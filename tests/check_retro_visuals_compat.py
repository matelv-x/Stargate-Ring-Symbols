import importlib.util
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory


ring_root = Path(__file__).resolve().parents[1]
retro_root = Path(sys.argv[1])
source_path = Path(sys.argv[2])

ring_source = (ring_root / "install_overlay.py").read_text(encoding="utf-8")
start = ring_source.index("def install_browser_audio(")
end = ring_source.index("\ndef remove_html(", start)
ring = {
    "re": re,
    "fail": lambda message: (_ for _ in ()).throw(SystemExit(message)),
}
exec(ring_source[start:end], ring)

spec = importlib.util.spec_from_file_location(
    "retro_visuals_patch", retro_root / "patch_retro_visuals.py"
)
retro = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retro)

with TemporaryDirectory() as temporary:
    path = Path(temporary) / "dial.js"
    original = source_path.read_text(encoding="utf-8")
    path.write_text(ring["patch_outgoing_queue"](original, "compat"), encoding="utf-8")
    retro.patch_dial(path)
    combined = path.read_text(encoding="utf-8")
    assert "RING_SYMBOLS_OUTGOING_QUEUE_FIX_STATE_START" in combined
    assert "RETRO_VISUALS_INCOMING_GLYPH_DELAY" in combined
    assert "shouldDisplayIncomingGlyphs()" in combined
    assert "updateDestination(bufferChange)" not in combined
    assert combined.count("completeChevronVisual(locked_chevrons)") == 1
    retro.patch_dial(path)
    assert combined == path.read_text(encoding="utf-8")

print("Ring Symbols -> Retro Visuals compatibility: PASS")
