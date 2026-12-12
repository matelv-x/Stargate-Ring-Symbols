(function () {
  const state = {lastRollLocked: 0};
  function stopLoop() {}
  function chevronOutgoingSequence() {}
  function isIncoming() { return false; }
  function isOutgoing() { return true; }

  function handleChevronAudio(previous, status) {
    if (!previous) return;
    const locked = 1;
    const previousLocked = 0;
    if (locked <= previousLocked) return;

    stopLoop('roll');
    state.lastRollLocked = locked;

    const incoming = isIncoming(status) && !isOutgoing(status);
    for (let i = previousLocked + 1; i <= locked; i += 1) {
      chevronOutgoingSequence();
    }
  }

  window.StargateBrowserAudio = {
      glyphLandedInBox() {
        stopLoop('roll');
      },
  };
})();
