// ShotSift v0.3 UI glue: sessions, views, keyboard (C6), finish/restore, cheat sheet.
import { api, el, S, visiblePhotos } from "./api.js";
import { initBrowse, openBrowse } from "./browse.js";
import { initGrid, renderGrid, scrollToCurrent } from "./grid.js";
import { installKeys } from "./keys.js";
import { renderLoupe, toggleZoom } from "./loupe.js";
import { burstPhotos, renderCompare } from "./compare.js";
import { initExport, openExportPanel } from "./export.js";

const $ = (id) => document.getElementById(id);

function setView(view) {
  S.view = view;
  $("gridScroll").hidden = view !== "grid";
  $("loupeView").hidden = view !== "loupe";
  $("compareView").hidden = view !== "compare";
  if (view === "grid") { renderGrid(true); scrollToCurrent(); }
  if (view === "loupe") renderLoupe();
  if (view === "compare") { S.compareIndex = 0; renderCompare(); }
}

function currentPhoto() {
  const list = visiblePhotos();
  return list[S.current] || null;
}

function refreshCounts() {
  const rated = S.photos.filter((p) => p.rating).length;
  const rejected = S.photos.filter((p) => p.rejected).length;
  $("counts").textContent = `${S.photos.length} photos · ${rated} rated · ${rejected} rejected`;
}

function applyReturned(photos) {
  for (const updated of photos || []) {
    const idx = S.photos.findIndex((p) => p.pid === updated.pid);
    if (idx >= 0) S.photos[idx] = { ...S.photos[idx], ...updated };
  }
  refreshCounts();
  if (S.view === "grid") renderGrid(true);
  if (S.view === "loupe") renderLoupe();
  if (S.view === "compare") renderCompare();
}

async function act(action, value) {
  const person = S.view === "compare" ? burstPhotos()[S.compareIndex] : currentPhoto();
  if (!person || !S.sessionId) return;
  const data = await api(`/api/sessions/${S.sessionId}/actions`, {
    method: "POST",
    body: JSON.stringify({ photo_ids: [person.pid], action, value }),
  });
  applyReturned(data.photos);
  if ($("autoAdvance").checked && S.view === "loupe") {
    const list = visiblePhotos();
    if (S.current < list.length - 1) { S.current += 1; renderLoupe(); }
  }
}

async function undo() {
  if (!S.sessionId) return;
  const data = await api(`/api/sessions/${S.sessionId}/undo`, { method: "POST", body: "{}" });
  applyReturned(data.photos);
}

function move(delta) {
  const list = visiblePhotos();
  if (!list.length) return;
  if (S.view === "compare") {
    const burst = burstPhotos();
    S.compareIndex = Math.max(0, Math.min(burst.length - 1, S.compareIndex + delta));
    renderCompare();
    return;
  }
  S.current = Math.max(0, Math.min(list.length - 1, S.current + delta));
  if (S.view === "grid") scrollToCurrent();
  if (S.view === "loupe") renderLoupe();
}

async function loadPhotos() {
  const all = [];
  let offset = 0;
  for (;;) {
    const page = await api(`/api/sessions/${S.sessionId}/photos?offset=${offset}&limit=500`);
    all.push(...page.photos);
    offset += page.photos.length;
    if (offset >= page.total || page.photos.length === 0) break;
  }
  S.photos = all;
  S.current = 0;
  refreshCounts();
  setView("grid");
}

async function pollSession(sessionId) {
  $("progressWrap").hidden = false;
  for (;;) {
    const s = await api(`/api/sessions/${sessionId}`);
    $("progressLabel").textContent =
      s.status === "error" ? `Error: ${s.error}` :
      `${s.phase} ${s.done} / ${s.total}`;
    $("progressBar").value = s.total ? s.done / s.total : 0;
    if (s.status === "done" || s.status === "error") {
      $("progressWrap").hidden = s.status === "done";
      if (s.status === "error") { alert(`Session failed: ${s.error}`); return; }
      await loadPhotos();
      return;
    }
    await new Promise((r) => setTimeout(r, 300));
  }
}

async function startSession(folder) {
  S.eventName = $("eventName").value.trim();
  const session = await api("/api/sessions", {
    method: "POST", body: JSON.stringify({ folder }),
  });
  S.sessionId = session.id;
  $("sessionLabel").textContent = folder;
  $("landing").hidden = true;
  $("toolbar").hidden = false;
  await pollSession(session.id);
}

async function refreshRecent() {
  const list = $("recentList");
  list.replaceChildren();
  try {
    const data = await api("/api/sessions");
    for (const s of data.sessions) {
      const li = el("li");
      const b = el("button", `${s.folder} (${s.photo_count || 0} photos, ${s.status})`);
      b.type = "button";
      b.addEventListener("click", async () => {
        S.sessionId = s.id;
        $("sessionLabel").textContent = s.folder;
        $("landing").hidden = true;
        $("toolbar").hidden = false;
        await pollSession(s.id);
      });
      li.appendChild(b);
      list.appendChild(li);
    }
  } catch { /* landing still usable */ }
}

function init() {
  initBrowse();
  initGrid();
  initExport(() => { $("exportModal").hidden = true; });

  $("openFolderBtn").addEventListener("click", () => openBrowse(startSession, "Open a card folder"));
  $("landingOpenBtn").addEventListener("click", () => openBrowse(startSession, "Open a card folder"));
  $("viewGridBtn").addEventListener("click", () => setView("grid"));
  $("viewLoupeBtn").addEventListener("click", () => setView("loupe"));
  $("viewCompareBtn").addEventListener("click", () => setView("compare"));
  $("exportBtn").addEventListener("click", () => openExportPanel());
  $("helpBtn").addEventListener("click", () => { $("cheatSheet").hidden = false; });
  $("cheatCloseBtn").addEventListener("click", () => { $("cheatSheet").hidden = true; });
  window.addEventListener("shotsift:loupe", () => setView("loupe"));
  $("hintFilter").addEventListener("change", (e) => {
    S.filterHint = e.target.value; S.current = 0; renderGrid(true);
  });
  $("acceptAiBtn").addEventListener("click", async () => {
    if (!S.sessionId) return;
    const picks = S.photos.filter((p) => p.ai_best).length;
    if (!window.confirm(`Apply suggested ratings to ${picks} AI pick(s)? You can undo with Ctrl+Z.`)) return;
    const data = await api(`/api/sessions/${S.sessionId}/accept-ai`, { method: "POST", body: "{}" });
    applyReturned(data.photos);
  });
  $("finishBtn").addEventListener("click", async () => {
    if (!S.sessionId) return;
    const rejected = S.photos.filter((p) => p.rejected && !p.moved).length;
    if (!window.confirm(`Move ${rejected} rejected photo(s) (both halves of pairs) into _rejected/ beside the originals? Nothing is deleted; Restore reverses this.`)) return;
    try {
      const result = await api(`/api/sessions/${S.sessionId}/finish`, { method: "POST", body: "{}" });
      await loadPhotos();
      alert(`Finished: moved ${result.moved_files} file(s).`);
    } catch (e) { alert(e.message); }
  });
  $("restoreBtn").addEventListener("click", async () => {
    if (!S.sessionId) return;
    try {
      const result = await api(`/api/sessions/${S.sessionId}/restore`, { method: "POST", body: "{}" });
      await loadPhotos();
      alert(`Restored ${result.restored_files} file(s).`);
    } catch (e) { alert(e.message); }
  });

  installKeys((e) => {
    if (e.key === "Escape") {
      $("cheatSheet").hidden = true;
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); undo().catch(alert); return; }
    if (!S.sessionId) return;
    const k = e.key;
    if (k >= "1" && k <= "5") { act("rate", Number(k)).catch((err) => alert(err.message)); }
    else if (k === "0" || k.toLowerCase() === "x") { if (k !== "X" || !e.shiftKey) act("reject").catch((err) => alert(err.message)); }
    else if (k.toLowerCase() === "u") { act("clear").catch((err) => alert(err.message)); }
    else if (k === "ArrowRight" || k === "ArrowDown") { e.preventDefault(); move(1); }
    else if (k === "ArrowLeft" || k === "ArrowUp") { e.preventDefault(); move(-1); }
    else if (k.toLowerCase() === "g") setView("grid");
    else if (k.toLowerCase() === "l" || k === " ") { e.preventDefault(); setView("loupe"); }
    else if (k.toLowerCase() === "c") setView("compare");
    else if (k.toLowerCase() === "z") toggleZoom();
    else if (k.toLowerCase() === "a") { const cb = $("autoAdvance"); cb.checked = !cb.checked; }
    else if (k === "?") { $("cheatSheet").hidden = !$("cheatSheet").hidden; }
  });

  refreshRecent();
  const folderParam = new URLSearchParams(location.search).get("folder");
  if (folderParam) startSession(folderParam).catch((e) => alert(e.message));
}

init();
