// Keyboard handling (SPEC C6). Ignored while typing, except Escape.
export function isTyping(e) {
  const t = e.target;
  return t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable);
}

export function installKeys(handler) {
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { handler(e); return; }
    if (document.querySelector(".modal:not([hidden])")) return;
    if (isTyping(e)) return;
    handler(e);
  });
}
