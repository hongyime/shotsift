// Shared state + API client. Names from the server are rendered as text only (V12).
export const S = {
  sessionId: null,
  photos: [],
  view: "grid",
  current: 0,
  filterHint: "",
  compareIndex: 0,
  browseTarget: null, // callback(path)
  eventName: "",
  selected: new Set(),
  anchorIndex: null,
  sortMode: "capture",
  resumedFor: null,
};
// Auth rides the HttpOnly cookie set by the bootstrap response (V38);
// the token never enters JS storage or URLs.
{
  const u = new URL(location.href);
  u.searchParams.delete("t");
  history.replaceState({}, "", u.pathname + u.search + u.hash);
}

export function el(tag, text, cls) {
  const n = document.createElement(tag);
  if (text != null) n.textContent = text;
  if (cls) n.className = cls;
  return n;
}

const modalReturnFocus = new Map();

function modalFocusables(modal) {
  return [...modal.querySelectorAll("button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [href], [tabindex]:not([tabindex='-1'])")]
    .filter((node) => !node.hidden);
}

export function initModal(id) {
  const modal = document.getElementById(id);
  modal.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      closeModal(id);
      return;
    }
    if (event.key !== "Tab") return;
    const items = modalFocusables(modal);
    if (!items.length) return;
    const index = items.indexOf(document.activeElement);
    if (event.shiftKey && index <= 0) {
      event.preventDefault();
      items.at(-1).focus();
    } else if (!event.shiftKey && index === items.length - 1) {
      event.preventDefault();
      items[0].focus();
    }
  });
}

export function openModal(id) {
  const modal = document.getElementById(id);
  modalReturnFocus.set(id, document.activeElement);
  modal.hidden = false;
  requestAnimationFrame(() => (modal.querySelector("[data-autofocus]") || modalFocusables(modal)[0])?.focus());
}

export function closeModal(id) {
  const modal = document.getElementById(id);
  modal.hidden = true;
  const trigger = modalReturnFocus.get(id);
  modalReturnFocus.delete(id);
  if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
}

export function closeActiveModal() {
  const modal = document.querySelector(".modal:not([hidden])");
  if (modal) closeModal(modal.id);
}

export function showStatus(message) {
  document.getElementById("appStatus").textContent = message;
  document.getElementById("appError").textContent = "";
}

export function showError(message) {
  document.getElementById("appError").textContent = message;
}

export async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
  const res = await fetch(path, { ...opts, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `request failed: ${res.status}`);
  return data;
}

export function pidUrl(sessionId, pid, kind) {
  const encoded = pid.split("/").map(encodeURIComponent).join("/");
  return `/api/sessions/${sessionId}/photos/${encoded}/${kind}`;
}

export function visiblePhotos() {
  if (!S.filterHint) return S.photos;
  const hint = S.filterHint;
  return S.photos.filter((p) => p.ai_hint === hint || (hint === "Best" && p.ai_best));
}

export function photoAt(list, idx) {
  return list[Math.max(0, Math.min(idx, list.length - 1))];
}

export function prefetchPreview(pid) {
  if (!pid || !S.sessionId) return;
  const img = new Image();
  img.src = pidUrl(S.sessionId, pid, "preview");
}

export function prefetchNeighbours(indices) {
  for (const idx of indices) {
    const list = visiblePhotos();
    const photo = list[idx];
    if (photo) prefetchPreview(photo.pid);
  }
}
