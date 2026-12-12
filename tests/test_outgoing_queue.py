import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("ring_symbols", ROOT / "install_overlay.py")


def load_patch_function():
    # install_overlay.py is an executable installer with top-level argument
    # handling, so load only the helper definitions needed by this unit test.
    source = (ROOT / "install_overlay.py").read_text(encoding="utf-8")
    start = source.index("def install_browser_audio(")
    end = source.index("\ndef remove_html(", start)
    namespace = {"re": __import__("re"), "fail": lambda message: (_ for _ in ()).throw(SystemExit(message))}
    exec(source[start:end], namespace)
    return namespace["patch_outgoing_queue"], namespace["patch_browser_audio"]


PATCH, PATCH_AUDIO = load_patch_function()


BASE = """let bufferIndex = 0;
let lockedGlyphs = {};
let locked_chevrons = 0;
async function watch_dialing_status() {
      while (locked_chevrons < new_locked_chevrons) {
        lock(locked_chevrons);
        locked_chevrons += 1;
      }
}
function handleActiveGate() {
      const toRemove = document.querySelectorAll('.destination-glyphs div');
      toRemove.forEach(g => g.remove());
}
function handleDialingOut() {
      updateDestination(bufferChange);
}
function dial() {
    setTimeout(dial, 300);
    setTimeout(dial, 1300);
}
function displayGlyph() {
}
function lock(i) {}
// Clear all animations and get gate back into initial state
function resetGate() {
  notifyBrowserAudio('wormholeClosed');
  bufferIndex = 0;
  lockedGlyphs = {};
}
function updateDestination(lastXGlyphs) {
  const toAdd = buffer.slice(buffer.length - lastXGlyphs);
  toAdd.forEach(g => destinationGlyphs.append(g));
}

function updateTimer() {}
"""


class OutgoingQueuePatchTests(unittest.TestCase):
    def test_patch_is_idempotent_and_serialized(self):
        first = PATCH(BASE, "fixture")
        second = PATCH(first, "fixture")
        self.assertEqual(first, second)
        self.assertNotIn("updateDestination(bufferChange)", first)
        self.assertEqual(first.count("setTimeout(() => {\n    dialTimer = undefined;"), 1)
        self.assertIn("if (dialTimer !== undefined) {\n    return;", first)
        self.assertIn("completeChevronVisual(locked_chevrons)", first)
        self.assertIn("appendDestinationGlyph(index)", first)
        self.assertIn("notifyBrowserAudio('glyphLandedInBox')", first)
        self.assertIn("notifyBrowserAudio('outgoingChevronLocked')", first)
        self.assertIn("destinationGlyphCount = 0", first)

    def test_unknown_layout_is_rejected(self):
        with self.assertRaises(SystemExit):
            PATCH("function dial() {}", "unknown")

    def test_optional_browser_audio_is_deferred(self):
        source = """function handleChevronAudio() {
    stopLoop('roll');
    state.lastRollLocked = locked;

    const incoming = isIncoming(status) && !isOutgoing(status);
    for (let i = previousLocked + 1; i <= locked; i += 1) {
    }
}
const bridge = {
      glyphLandedInBox() {
        stopLoop('roll');
      },
};
"""
        result = PATCH_AUDIO(source, "fixture")
        self.assertIn("RING_SYMBOLS_OUTGOING_AUDIO_SEQUENCE", result)
        self.assertIn("outgoingChevronLocked()", result)
        self.assertLess(
            result.index("window.__ringSymbolsOwnsOutgoingChevronSequence"),
            result.index("stopLoop('roll');\n    state.lastRollLocked"),
        )
        self.assertEqual(result, PATCH_AUDIO(result, "fixture"))


if __name__ == "__main__":
    unittest.main()
