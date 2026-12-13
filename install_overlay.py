#!/usr/bin/env python3
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys


def fail(message):
    raise SystemExit(f"ERROR: {message}")


def load(name):
    return (assets / name).read_text(encoding="utf-8")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path, payload):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def prepare_install_state(files):
    state_dir = target / ".stargate-ring-symbols-addon"
    state_file = state_dir / "state.json"
    if state_file.is_file():
        state = json.loads(state_file.read_text(encoding="utf-8"))
        if state.get("schema") != 1:
            fail("unsupported Ring Symbols state schema")
        changed = False
        for path in files:
            key = str(path.relative_to(target))
            original = state_dir / "originals" / key
            if key not in state.get("files", {}):
                original.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, original)
                state["files"][key] = {"original_sha256": sha256(original)}
                changed = True
            elif not original.is_file():
                fail(f"incomplete Ring Symbols state for {key}")
        if changed:
            write_json(state_file, state)
        return state

    state = {"schema": 1, "files": {}}
    for path in files:
        key = str(path.relative_to(target))
        original = state_dir / "originals" / key
        original.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, original)
        state["files"][key] = {"original_sha256": sha256(original)}
    write_json(state_file, state)
    return state


def record_installed_state(files, state):
    state_dir = target / ".stargate-ring-symbols-addon"
    for path in files:
        key = str(path.relative_to(target))
        state["files"][key]["installed_sha256"] = sha256(path)
    write_json(state_dir / "state.json", state)


def restore_recorded_state(files):
    state_dir = target / ".stargate-ring-symbols-addon"
    state_file = state_dir / "state.json"
    if not state_file.is_file():
        return False

    state = json.loads(state_file.read_text(encoding="utf-8"))
    if state.get("schema") != 1:
        fail("unsupported Ring Symbols state schema")

    restore_plan = []
    for path in files:
        key = str(path.relative_to(target))
        record = state.get("files", {}).get(key)
        original = state_dir / "originals" / key
        if not record or not original.is_file():
            fail(f"incomplete Ring Symbols uninstall state for {key}")
        if sha256(original) != record.get("original_sha256"):
            fail(f"Ring Symbols original snapshot checksum failed for {key}")
        current_hash = sha256(path)
        allowed = {record.get("original_sha256"), record.get("installed_sha256")}
        if current_hash not in allowed:
            if key == "retro/js/dial.js" and "function shouldDisplayIncomingGlyphs()" in path.read_text(
                encoding="utf-8", errors="replace"
            ):
                fail(
                    "Retro Visuals changed retro/js/dial.js after Ring Symbols. "
                    "To preserve both add-ons, uninstall Retro Visuals first, "
                    "then uninstall Ring Symbols, and reinstall Retro Visuals "
                    "if you still want to use it. No file was overwritten."
                )
            fail(
                f"refusing to overwrite later changes in {key}. "
                "Remove the add-on that changed this file after Ring Symbols, "
                "then retry. No file was overwritten."
            )
        if current_hash != record.get("original_sha256"):
            restore_plan.append((original, path))

    for original, path in restore_plan:
        shutil.copy2(original, path)
        print(f"Restored exact pre-install file: {path}")
    shutil.rmtree(state_dir)
    return True


def restore_legacy_state(files):
    html_files = files[:2]
    if not all("sg1-ring-segment" in path.read_text(encoding="utf-8", errors="replace") for path in html_files):
        fail("legacy Ring Symbols markers are incomplete; no files were restored")

    backup_root = target / "backups"
    for candidate in sorted(backup_root.glob("ring-symbols-overlay-*"), reverse=True):
        originals = [candidate / path.relative_to(target) for path in files]
        if not all(path.is_file() for path in originals):
            continue
        first_html = originals[0].read_text(encoding="utf-8", errors="replace")
        second_html = originals[1].read_text(encoding="utf-8", errors="replace")
        if "sg1-ring-segment" in first_html or "sg1-ring-segment" in second_html:
            continue
        for original, path in zip(originals, files):
            shutil.copy2(original, path)
            print(f"Restored legacy pre-install file: {path}")
        print(f"Legacy source snapshot: {candidate}")
        return
    fail("no safe pre-install Ring Symbols snapshot was found")


def write_if_changed(path, text):
    original = path.read_text(encoding="utf-8", errors="replace")
    if text == original:
        print(f"Already current: {path}")
        return
    path.write_text(text, encoding="utf-8")
    print(f"Updated: {path}")


def replace_ring_svg(text, svg):
    pattern = re.compile(
        r'(<div class="gate ring-3">\s*<!-- prettier-ignore -->\s*)<svg[\s\S]*?</svg>',
        re.I,
    )
    if not pattern.search(text):
        fail("cannot find Retro ring-3 SVG")
    return pattern.sub(lambda match: match.group(1) + svg.rstrip(), text, count=1)


def install_html(path):
    text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    style_pattern = re.compile(
        r'    <style>\s*/\* SG-1 ring-3 real 39 segment ring \+ glyphs \*/[\s\S]*?</style>\n',
        re.I,
    )
    if style_pattern.search(text):
        text = style_pattern.sub(style + "\n", text, count=1)
    else:
        marker = '    <link rel="preconnect" href="https://fonts.googleapis.com" />'
        if marker not in text:
            fail(f"cannot find style insertion point in {path}")
        text = text.replace(marker, style + "\n" + marker, 1)
    if 'class="sg1-ring-segment"' not in text:
        text = replace_ring_svg(text, ring_svg)
    loader_pattern = re.compile(
        r'    <script>\s*\(function \(\) \{\s*const centerX = 336\.5;[\s\S]*?</script>\n'
        r'(?=    <script type="module" src="js/startup\.js"></script>)',
        re.I,
    )
    if loader_pattern.search(text):
        text = loader_pattern.sub(lambda _match: loader, text, count=1)
    else:
        marker = '    <script type="module" src="js/startup.js"></script>'
        if marker not in text:
            fail(f"cannot find script insertion point in {path}")
        text = text.replace(marker, loader + marker, 1)
    text = re.sub(
        r'js/dial\.js(?:\?v=[^"\']*)?',
        f"js/dial.js?v=ring-symbols-overlay-{stamp}",
        text,
    )
    if (target / "retro/js/browser_audio.js").is_file():
        text = re.sub(
            r'js/browser_audio\.js(?:\?v=[^"\']*)?',
            f"js/browser_audio.js?v=ring-symbols-audio-{stamp}",
            text,
        )
    write_if_changed(path, text)


def install_js(path):
    text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    helpers_pattern = re.compile(
        r"// Backend Stargate logic:[\s\S]*?(?=\n\nlet lockedGlyphs = \{\};)",
    )
    if helpers_pattern.search(text):
        text = helpers_pattern.sub(helpers.rstrip(), text, count=1)
    else:
        marker = "let lastGateRotation = 0;\n"
        if marker not in text:
            fail(f"cannot find ring helper insertion point in {path}")
        text = text.replace(marker, marker + helpers, 1)
    pattern = re.compile(
        r"// That's a neat trick\nfunction trySpinning\(\) \{[\s\S]*?(?=async function dhd_press)",
    )
    if not pattern.search(text):
        fail(f"cannot find Retro ring animation block in {path}")
    text = pattern.sub(spinning, text, count=1)
    text = patch_outgoing_queue(text, path)
    if "function shouldDisplayIncomingGlyphs()" in text:
        print(
            "Compatibility: Retro Visuals detected. Install and update order "
            "is supported; when removing both, uninstall Retro Visuals first."
        )
    write_if_changed(path, text)


def install_browser_audio(path):
    text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    patched = patch_browser_audio(text, path)
    if patched is not None:
        write_if_changed(path, patched)


def patch_browser_audio(text, path="browser_audio.js"):
    if "RING_SYMBOLS_OUTGOING_AUDIO_SEQUENCE" not in text:
        anchor = """    stopLoop('roll');
    state.lastRollLocked = locked;

    const incoming = isIncoming(status) && !isOutgoing(status);
    for (let i = previousLocked + 1; i <= locked; i += 1) {"""
        replacement = """    const incoming = isIncoming(status) && !isOutgoing(status);
    // RING_SYMBOLS_OUTGOING_AUDIO_SEQUENCE
    if (!incoming && window.__ringSymbolsOwnsOutgoingChevronSequence) {
      state.lastRollLocked = locked;
      return;
    }
    stopLoop('roll');
    state.lastRollLocked = locked;
    for (let i = previousLocked + 1; i <= locked; i += 1) {"""
        if anchor not in text:
            print(f"Warning: optional browser audio sequence was not recognized: {path}")
            return None
        text = text.replace(anchor, replacement, 1)

    if "outgoingChevronLocked()" not in text:
        anchor = """      glyphLandedInBox() {
        stopLoop('roll');
      },"""
        replacement = """      glyphLandedInBox() {
        stopLoop('roll');
      },
      outgoingChevronLocked() {
        chevronOutgoingSequence();
      },"""
        if anchor not in text:
            fail(f"cannot safely add outgoing chevron bridge to {path}")
        text = text.replace(anchor, replacement, 1)
    return text


def replace_once(text, old, new, description, path):
    if new in text:
        return text
    count = text.count(old)
    if count != 1:
        fail(f"cannot safely patch {description} in {path}: found {count} anchors")
    return text.replace(old, new, 1)


def restore_destination_display(text, path):
    """Restore Retro's buffer-driven Destination display."""
    text = replace_once(
        text,
        "      setKeysDisabled(buffer);",
        "      appendDestinationGlyph(buffer.length - 1);\n      setKeysDisabled(buffer);",
        "show new destination glyphs when the address buffer grows",
        path,
    )
    text = replace_once(
        text,
        "  if (isOutgoing) {\n    appendDestinationGlyph(index);\n  }",
        "  if (isOutgoing && index < buffer.length) {\n    notifyBrowserAudio('glyphLandedInBox');\n  }",
        "keep ring audio synchronized with confirmed chevrons",
        path,
    )
    text = replace_once(
        text,
        "  // The backend buffer can grow by several symbols during rapid input. Only\n"
        "  // glyphs with a confirmed chevron may enter the destination boxes.",
        "  // One status update can add several symbols to the address buffer.",
        "describe destination glyph timing",
        path,
    )
    text = text.replace(
        "\n  notifyBrowserAudio('glyphLandedInBox');\n}\n"
        "// RING_SYMBOLS_OUTGOING_QUEUE_FIX_DESTINATION_END",
        "}\n// RING_SYMBOLS_OUTGOING_QUEUE_FIX_DESTINATION_END",
        1,
    )
    return replace_once(
        text,
        "    updateText(destination, gateStatus.connected_planet);",
        """    if (gateStatus.wormhole_active && destinationGlyphs.hasChildNodes()) {
      destinationGlyphs.replaceChildren();
    }
    updateText(
      destination,
      gateStatus.wormhole_active ? gateStatus.connected_planet : '',
    );""",
        "switch from destination glyphs to the connected gate name",
        path,
    )


def patch_outgoing_queue(text, path="dial.js"):
    """Serialize outgoing glyph visuals without changing incoming behavior."""
    state = """let bufferIndex = 0;
// RING_SYMBOLS_OUTGOING_QUEUE_FIX_STATE_START
let destinationGlyphCount = 0;
let dialTimer;
const visualTimers = new Set();
const DESTINATION_TO_CHEVRON_DELAY_MS = 120;
window.__ringSymbolsOwnsOutgoingChevronSequence = true;
// RING_SYMBOLS_OUTGOING_QUEUE_FIX_STATE_END"""
    text = replace_once(
        text,
        "let bufferIndex = 0;",
        state,
        "outgoing queue state",
        path,
    )
    text = replace_once(
        text,
        "        lock(locked_chevrons);",
        "        completeChevronVisual(locked_chevrons);",
        "confirmed chevron handling",
        path,
    )

    # Clear destination glyphs after processing all chevrons in this status
    # frame, including those confirmed in the frame that opens the wormhole.
    text = text.replace(
        "      const toRemove = document.querySelectorAll('.destination-glyphs div');\n"
        "      toRemove.forEach(g => g.remove());\n",
        "",
        1,
    )
    text = text.replace("      updateDestination(bufferChange);\n", "", 1)
    text = replace_once(
        text,
        "function dial() {\n",
        "function dial() {\n  if (dialTimer !== undefined) {\n    return;\n  }\n",
        "dial timer entry",
        path,
    )
    text = replace_once(
        text,
        "    setTimeout(dial, 300);",
        "    scheduleDial(300);",
        "fast dial timer",
        path,
    )
    text = replace_once(
        text,
        "    setTimeout(dial, 1300);",
        "    scheduleDial(1300);",
        "normal dial timer",
        path,
    )

    # Retro variants disagree about where the rolling-ring browser sound is
    # started.  Some start it only after locked_chevrons advances, which is
    # already the end of the physical ring movement.  Normalize every variant
    # so a newly created centre glyph starts the sound exactly once, in the
    # same status frame that begins the visual ring movement.
    audio_start_marker = "  // RING_SYMBOLS_OUTGOING_AUDIO_START\n"
    audio_start_block = (
        audio_start_marker
        + "  if (!firstStatus) {\n"
        + "    notifyBrowserAudio('glyphMoveStart');\n"
        + "  }\n"
    )
    text = text.replace(audio_start_block, "")
    text = re.sub(
        r"\n[ \t]*if \(!firstStatus(?: && bufferIndex < 9)?\) \{\s*"
        r"notifyBrowserAudio\('glyphMoveStart'\);\s*\}\n",
        "\n",
        text,
        count=1,
    )
    text = text.replace(
        audio_start_marker + "  notifyBrowserAudio('glyphMoveStart');\n",
        "",
    )
    text = re.sub(
        r"^[ \t]*notifyBrowserAudio\('glyphMoveStart'\);[ \t]*\n",
        "",
        text,
        flags=re.MULTILINE,
    )
    glyph_append = "  appendTarget.append(newGlyph2);\n  appendTarget.append(newGlyph);\n"
    if text.count(glyph_append) != 1:
        fail(f"cannot safely synchronize outgoing ring audio in {path}")
    text = text.replace(
        glyph_append,
        glyph_append
        + audio_start_block,
        1,
    )

    schedule = """// RING_SYMBOLS_OUTGOING_QUEUE_FIX_TIMER_START
function scheduleDial(delay) {
  if (dialTimer !== undefined) {
    return;
  }

  dialTimer = setTimeout(() => {
    dialTimer = undefined;
    dial();
  }, delay);
}
// RING_SYMBOLS_OUTGOING_QUEUE_FIX_TIMER_END

"""
    if "RING_SYMBOLS_OUTGOING_QUEUE_FIX_TIMER_START" not in text:
        marker = "function displayGlyph() {\n"
        if text.count(marker) != 1:
            fail(f"cannot safely insert serialized dial timer in {path}")
        text = text.replace(marker, schedule + marker, 1)

    completion = """// RING_SYMBOLS_OUTGOING_QUEUE_FIX_COMPLETION_START
function completeChevronVisual(index) {
  const isOutgoing =
    gateStatus.address_buffer_outgoing.length > 0 &&
    gateStatus.address_buffer_incoming.length === 0;

  if (isOutgoing) {
    appendDestinationGlyph(index);
  }

  if (firstStatus) {
    lock(index);
    return;
  }

  const timerId = setTimeout(() => {
    visualTimers.delete(timerId);
    if (isOutgoing) {
      notifyBrowserAudio('outgoingChevronLocked');
    }
    lock(index);
  }, isOutgoing ? DESTINATION_TO_CHEVRON_DELAY_MS : 0);
  visualTimers.add(timerId);
}
// RING_SYMBOLS_OUTGOING_QUEUE_FIX_COMPLETION_END

"""
    if "RING_SYMBOLS_OUTGOING_QUEUE_FIX_COMPLETION_START" not in text:
        marker = "// Clear all animations and get gate back into initial state\n"
        if text.count(marker) != 1:
            fail(f"cannot safely insert confirmed chevron sequence in {path}")
        text = text.replace(marker, completion + marker, 1)

    reset = """  // RING_SYMBOLS_OUTGOING_QUEUE_FIX_RESET_START
  if (dialTimer !== undefined) {
    clearTimeout(dialTimer);
    dialTimer = undefined;
  }
  visualTimers.forEach(timerId => clearTimeout(timerId));
  visualTimers.clear();
  // RING_SYMBOLS_OUTGOING_QUEUE_FIX_RESET_END
"""
    if "RING_SYMBOLS_OUTGOING_QUEUE_FIX_RESET_START" not in text:
        pattern = re.compile(
            r"(function resetGate\(\) \{\n(?:  notifyBrowserAudio\('wormholeClosed'\);\n)?)(\n?)"
        )
        text, count = pattern.subn(r"\1\n" + reset, text, count=1)
        if count != 1:
            fail(f"cannot safely add outgoing queue reset in {path}")
    text = replace_once(
        text,
        "  bufferIndex = 0;\n  lockedGlyphs = {};",
        "  bufferIndex = 0;\n  destinationGlyphCount = 0;\n  lockedGlyphs = {};",
        "destination counter reset",
        path,
    )

    destination_pattern = re.compile(
        r"function updateDestination\(lastXGlyphs\) \{[\s\S]*?\n\}\n\n(?=function updateTimer\()"
    )
    destination = """// RING_SYMBOLS_OUTGOING_QUEUE_FIX_DESTINATION_START
function appendDestinationGlyph(index) {
  // The backend buffer can grow by several symbols during rapid input. Only
  // glyphs with a confirmed chevron may enter the destination boxes.
  if (index < destinationGlyphCount || index >= buffer.length) {
    return;
  }

  while (destinationGlyphCount <= index && destinationGlyphCount < buffer.length) {
    const glyphIndex = buffer[destinationGlyphCount];
    const symbol = symbols.find(x => x['index'] === glyphIndex);
    if (!symbol) {
      break;
    }

    const glyph = document.createElement('div');
    glyph.dataset.bufferIndex = `${destinationGlyphCount}`;
    glyph.innerHTML = symbol.imageData;
    destinationGlyphs.append(glyph);
    destinationGlyphCount += 1;
  }

  notifyBrowserAudio('glyphLandedInBox');
}
// RING_SYMBOLS_OUTGOING_QUEUE_FIX_DESTINATION_END

"""
    if "RING_SYMBOLS_OUTGOING_QUEUE_FIX_DESTINATION_START" not in text:
        text, count = destination_pattern.subn(destination, text, count=1)
        if count != 1:
            fail(f"cannot safely replace destination updater in {path}")

    return restore_destination_display(text, path)


def remove_html(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    text = text.replace(style + "\n", "")
    text = text.replace(style, "")
    text = text.replace(loader, "")
    text = re.sub(
        r'js/dial\.js\?v=ring-symbols-overlay-[^"\']+',
        "js/dial.js",
        text,
    )
    text = re.sub(
        r'js/browser_audio\.js\?v=ring-symbols-audio-[^"\']+',
        "js/browser_audio.js",
        text,
    )
    if 'class="sg1-ring-segment"' in text:
        text = replace_ring_svg(text, base_ring_svg)
    write_if_changed(path, text)


def remove_js(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    text = text.replace(helpers, "")
    text = re.sub(
        r"\n?function centerGlyphInRing\(glyph\) \{[\s\S]*?\n\}\n"
        r"(?:\nfunction lockGlyphInBox\(glyph\) \{[\s\S]*?\n\}\n)?\n"
        r"(?=function dial\(\) \{)",
        "\n",
        text,
        count=1,
    )
    text = text.replace("lockGlyphInBox(newGlyph)", "newGlyph.classList.add('locked')")
    text = text.replace("lockGlyphInBox(newGlyph2)", "newGlyph2.classList.add('locked')")
    text = text.replace(
        "  centerGlyphInRing(newGlyph);\n"
        "  centerGlyphInRing(newGlyph2);\n",
        "",
    )
    # Retro Visuals owns shouldDisplayIncomingGlyphs and its incoming-symbol
    # behavior. Restore the legacy guards only when that separate integration
    # is not present.
    if "function shouldDisplayIncomingGlyphs()" not in text:
        text = text.replace(
            "buffer.length > bufferIndex\n    ) {",
            "buffer.length > bufferIndex &&\n"
            "      gateStatus.address_buffer_incoming.length <= 0\n"
            "    ) {",
            1,
        )
        text = text.replace(
            "if (bufferIndex < 9) {",
            "if (bufferIndex < 9 && gateStatus.address_buffer_incoming.length <= 0) {",
            1,
        )
    pattern = re.compile(
        r"// That's a neat trick\nfunction trySpinning\(\) \{[\s\S]*?(?=async function dhd_press)",
    )
    if pattern.search(text):
        text = pattern.sub(base_spinning, text, count=1)
    write_if_changed(path, text)


target = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/pi/sg1_v4/web")
remove = "--remove" in sys.argv[2:]
if (target / "web/retro").is_dir():
    target = target / "web"
if not (target / "retro").is_dir():
    fail(f"target web folder not found: {target}")

assets = Path(__file__).resolve().parent / "assets"
stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
style = load("ring-symbols-style.html")
ring_svg = load("ring-symbols-svg.html")
loader = load("ring-symbols-loader.html")
helpers = load("ring-position-helpers.js")
spinning = load("ring-position-spinning.js")
base_ring_svg = load("base-ring-svg.html")
base_spinning = load("base-ring-position-spinning.js")

files = [
    target / "retro/dial.html",
    target / "retro/dial9.html",
    target / "retro/js/dial.js",
]
browser_audio = target / "retro/js/browser_audio.js"
if browser_audio.is_file():
    files.append(browser_audio)
for path in files:
    if not path.is_file():
        fail(f"missing file: {path}")

install_state = None if remove else prepare_install_state(files)

backup_base = target / "backups" / f"ring-symbols-overlay-{stamp}"
backup = backup_base
suffix = 1
while backup.exists():
    backup = Path(f"{backup_base}-{suffix}")
    suffix += 1
for path in files:
    destination = backup / path.relative_to(target)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, destination)
print(f"Backup saved: {backup}")

if remove:
    if not restore_recorded_state(files):
        restore_legacy_state(files)
else:
    for path in files[:2]:
        install_html(path)
    install_js(files[2])
    if browser_audio.is_file():
        install_browser_audio(browser_audio)
    record_installed_state(files, install_state)
print("Ring Symbols overlay removed." if remove else "Ring Symbols overlay installed.")
