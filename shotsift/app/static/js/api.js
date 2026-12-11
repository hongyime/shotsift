// Shared state + API client. Names from the server are rendered as text only (V12).
export const S = {
  token: new URLSearchParams(location.search).get("t") || sessionStorage.getItem("shotsift-token") || "",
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
if (S.token) sessionStorage.setItem("shotsift-token", S.token);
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

export async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json", "X-Shotsift-Token": S.token, ...(opts.headers || {}) };
  const res = await fetch(path, { ...opts, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `request failed: ${res.status}`);
  return data;
}

export function pidUrl(sessionId, pid, kind) {
  const encoded = pid.split("/").map(encodeURIComponent).join("/");
  return `/api/sessions/${sessionId}/photos/${encoded}/${kind}?t=${encodeURIComponent(S.token)}`;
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
