// ShotSift v0.3 UI glue: sessions, views, keyboard (C6), finish/restore, cheat sheet.
import { api, closeActiveModal, closeModal, el, initModal, openModal, pidUrl, S, showError, showStatus, visiblePhotos } from "./api.js";
import { initBrowse, openBrowse } from "./browse.js";
import { initGrid, renderGrid, scrollToCurrent, starsText } from "./grid.js";
import { installKeys } from "./keys.js";
import { renderLoupe, toggleZoom } from "./loupe.js";
import { burstPhotos, renderCompare } from "./compare.js";
import { initExport, openExportPanel } from "./export.js";

const $ = (id) => document.getElementById(id);

let _persistTimer = null;
function persistState() {
  if (!S.sessionId) return;
  clearTimeout(_persistTimer);
  const photo = currentPhoto();
  const payload = {
    current_pid: photo ? photo.pid : "",
    view: S.view,
    selected_pids: [...S.selected],
    sort_mode: S.sortMode,
  };
  _persistTimer = setTimeout(async () => {
    try {
      await api(`/api/sessions/${S.sessionId}/state`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
    } catch { /* resume is best-effort */ }
  }, 250);
}

function setView(view) {
  S.view = view;
  persistState();
  $("gridScroll").hidden = view !== "grid";
  $("loupeView").hidden = view !== "loupe";
  $("compareView").hidden = view !== "compare";
  for (const [id, name] of [["viewGridBtn", "grid"], ["viewLoupeBtn", "loupe"], ["viewCompareBtn", "compare"]]) {
    $(id).setAttribute("aria-pressed", String(view === name));
  }
  if (view === "grid") { renderGrid(true); scrollToCurrent(); }
  if (view === "loupe") renderLoupe();
  if (view === "compare") { S.compareIndex = 0; renderCompare(); }
  syncFocus();
}

function currentPhoto() {
  const list = visiblePhotos();
  return list[S.current] || null;
}

function focusIndex() {
  if (S.view === "compare") {
    const photo = burstPhotos()[S.compareIndex];
    const idx = photo ? visiblePhotos().findIndex((p) => p.pid === photo.pid) : -1;
    if (idx >= 0) return idx;
  }
  return S.current;
}

function focusedPhoto() {
  return visiblePhotos()[focusIndex()] || currentPhoto();
}

function photoLine(p) {
  return `${p.name} · ${p.kind} · ${p.make || ""} ${p.model || ""} · ` +
    `${p.captured_at || "no capture time"} · rating ${starsText(p.rating)}` +
    (p.ai_hint ? ` · AI: ${p.ai_hint}` : "") + (p.rejected ? " · rejected" : "");
}

const FILMSTRIP_WINDOW = 30; // V31: at most 61 thumbnails regardless of photo count

function renderCurrent() {
  const photo = focusedPhoto();
  const list = visiblePhotos();
  const line = photo ? photoLine(photo) : "";
  $("positionLabel").textContent = list.length ? `${focusIndex() + 1} / ${list.length}` : "";
  $("loupeMeta").textContent = line;
  const overlayToggle = $("metadataOverlayToggle");
  const available = Boolean(photo) && ["loupe", "compare"].includes(S.view);
  if (!available) overlayToggle.setAttribute("aria-pressed", "false");
  overlayToggle.disabled = !available;
  const overlay = $("metadataOverlay");
  const visible = available && overlayToggle.getAttribute("aria-pressed") === "true";
  overlay.hidden = !visible;
  overlay.textContent = visible ? line : "";
}

function toggleRail(panelId, toggleId) {
  const panel = $(panelId);
  const toggle = $(toggleId);
  const expanded = panel.hidden;
  if (!expanded && panel.contains(document.activeElement)) toggle.focus();
  setRailExpanded(panelId, toggleId, expanded);
}

function setRailExpanded(panelId, toggleId, expanded) {
  $(panelId).hidden = !expanded;
  $(toggleId).setAttribute("aria-expanded", String(expanded));
  document.body.classList.toggle(`${panelId}-collapsed`, !expanded);
}

function resetDeckRails() {
  setRailExpanded("rail", "railToggle", !window.matchMedia("(max-width: 820px)").matches);
  setRailExpanded("inspector", "inspectorToggle", true);
}

function keepNativeButtonKeys(id) {
  $(id).addEventListener("keydown", (event) => {
    if (event.key === " " || event.key === "Enter") event.stopPropagation();
  });
}

function renderFilmstrip() {
  const strip = $("filmstrip");
  strip.replaceChildren();
  const list = visiblePhotos();
  if (!S.sessionId || !list.length) return;
  const center = focusIndex();
  const lo = Math.max(0, center - FILMSTRIP_WINDOW);
  const hi = Math.min(list.length - 1, center + FILMSTRIP_WINDOW);
  for (let i = lo; i <= hi; i++) {
    const p = list[i];
    const item = el("button", null, "filmstripItem" + (i === center ? " current" : ""));
    item.type = "button";
    item.setAttribute("aria-label", `View ${p.name}`);
    const thumb = el("img", null);
    thumb.alt = p.name + " thumbnail";
    thumb.src = pidUrl(S.sessionId, p.pid, "thumb");
    thumb.onerror = () => item.remove();
    item.addEventListener("click", () => {
      S.current = i;
      if (S.view === "compare") S.compareIndex = 0;
      setView(S.view);
    });
    item.appendChild(thumb);
    strip.appendChild(item);
  }
}

function syncFocus() {
  renderCurrent();
  renderFilmstrip();
}

function refreshCounts() {
  const rated = S.photos.filter((p) => p.rating).length;
  const rejected = S.photos.filter((p) => p.rejected).length;
  $("counts").textContent = `${S.photos.length} photos · ${rated} rated · ${rejected} rejected`;
  $("selectionCount").textContent = S.selected.size ? `${S.selected.size} selected` : "";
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
  syncFocus();
}

async function act(action, value) {
  const person = S.view === "compare" ? burstPhotos()[S.compareIndex] : currentPhoto();
  if (!person || !S.sessionId) return;
  const targets = S.view !== "compare" && S.selected.size > 0 ? [...S.selected] : [person.pid];
  const data = await api(`/api/sessions/${S.sessionId}/actions`, {
    method: "POST",
    body: JSON.stringify({ photo_ids: targets, action, value }),
  });
  persistState();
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
  refreshHistory();
}

async function redo() {
  if (!S.sessionId) return;
  const data = await api(`/api/sessions/${S.sessionId}/redo`, { method: "POST", body: "{}" });
  applyReturned(data.photos);
  refreshHistory();
}

async function refreshHistory() {
  const list = $("historyList");
  if (!list || !S.sessionId) return;
  try {
    const data = await api(`/api/sessions/${S.sessionId}/actions/history`);
    list.replaceChildren();
    for (const b of data.batches) {
      const li = el("li", `${b.action} ×${b.count} · ${b.created_at}${b.undone ? " (undone)" : ""}`);
      list.appendChild(li);
    }
    if (!data.batches.length) list.appendChild(el("li", "no actions yet"));
  } catch { /* panel only */ }
}

async function refreshCacheStats() {
  const target = $("cacheStats");
  if (!target) return;
  try {
    const stats = await api("/api/cache/stats");
    const mb = (n) => `${(n / 1048576).toFixed(1)} MB`;
    target.textContent =
      `cache: thumbs ${stats.thumbs.files} files (${mb(stats.thumbs.bytes)}) · ` +
      `previews ${stats.previews.files} files (${mb(stats.previews.bytes)})`;
  } catch { target.textContent = "cache: unavailable"; }
}

let safetyMode = "finish";

function safetyCounts() {
  return {
    rejected: S.photos.filter((p) => p.rejected && !p.moved).length,
    moved: S.photos.filter((p) => p.moved).length,
  };
}

function renderSafety() {
  const { rejected, moved } = safetyCounts();
  const body = $("safetyBody");
  body.replaceChildren();
  const confirm = $("safetyConfirmBtn");
  confirm.hidden = false;
  $("safetyRestoreBtn").hidden = true;
  if (safetyMode === "finish") {
    $("safetyTitle").textContent = "Finish session";
    body.appendChild(el("p", `${rejected} rejected photo(s) will move into _rejected/ beside the originals.`));
    body.appendChild(el("p", "RAW+JPEG pairs move together. Nothing is deleted, and Restore moves them back.", "muted"));
    confirm.textContent = `Move ${rejected} rejected photo(s)`;
    confirm.disabled = rejected === 0;
  } else {
    $("safetyTitle").textContent = "Restore rejects";
    body.appendChild(el("p", `${moved} photo(s) currently in _rejected/ will move back beside the originals.`));
    confirm.textContent = `Restore ${moved} photo(s)`;
    confirm.disabled = moved === 0;
  }
}

function openSafety(mode) {
  safetyMode = mode;
  $("safetyStatus").textContent = "";
  renderSafety();
  openModal("safetySheet");
}

async function runSafety() {
  if (!S.sessionId) return;
  const btn = $("safetyConfirmBtn");
  btn.disabled = true; // V30: the server also 409s a concurrent Finish
  try {
    if (safetyMode === "finish") {
      const result = await api(`/api/sessions/${S.sessionId}/finish`, { method: "POST", body: "{}" });
      await loadPhotos();
      $("safetyStatus").textContent = `Finished: moved ${result.moved_files} file(s).${result.errors?.length ? ` ${result.errors.length} missing file(s) — see History.` : ""}`;
      $("safetyBody").replaceChildren(
        el("p", `Moved ${result.moved_files} file(s) into _rejected/.`),
        el("p", result.errors?.length ? `${result.errors.length} file(s) could not be moved.` : "Nothing was deleted.", "muted"),
      );
      btn.hidden = true;
      $("safetyRestoreBtn").hidden = !(result.moved_files > 0 || safetyCounts().moved > 0);
    } else {
      const result = await api(`/api/sessions/${S.sessionId}/restore`, { method: "POST", body: "{}" });
      await loadPhotos();
      $("safetyStatus").textContent = `Restored ${result.restored_files} file(s).${result.errors?.length ? ` ${result.errors.length} file(s) missing from _rejected/.` : ""}`;
      $("safetyBody").replaceChildren(
        el("p", `Restored ${result.restored_files} file(s) beside the originals.`),
        el("p", result.errors?.length ? `${result.errors.length} file(s) were missing from _rejected/.` : "Everything moved back.", "muted"),
      );
      btn.hidden = true;
      $("safetyRestoreBtn").hidden = true;
    }
  } catch (e) {
    showError(e.message);
    $("safetyStatus").textContent = e.message;
    btn.disabled = false;
  }
}

function extendSelection(delta) {
  if (S.anchorIndex == null) S.anchorIndex = S.current;
  move(delta);
  const list = visiblePhotos();
  const [a, b] = [Math.min(S.anchorIndex, S.current), Math.max(S.anchorIndex, S.current)];
  S.selected = new Set(list.slice(a, b + 1).map((ph) => ph.pid));
  renderGrid(true);
  persistState();
  syncFocus();
}

function move(delta) {
  const list = visiblePhotos();
  if (!list.length) return;
  if (S.view === "compare") {
    const burst = burstPhotos();
    S.compareIndex = Math.max(0, Math.min(burst.length - 1, S.compareIndex + delta));
    renderCompare();
    syncFocus();
    return;
  }
  S.current = Math.max(0, Math.min(list.length - 1, S.current + delta));
  persistState();
  if (S.view === "grid") scrollToCurrent();
  if (S.view === "loupe") renderLoupe();
  syncFocus();
}

async function loadPhotos() {
  let resumeState = null;
  if (S.resumedFor !== S.sessionId) {
    try {
      resumeState = await api(`/api/sessions/${S.sessionId}`);
      if (resumeState.sort_mode) S.sortMode = resumeState.sort_mode;
      const sel = document.getElementById("sortSelect");
      if (sel) sel.value = S.sortMode;
    } catch { /* fresh session */ }
  }
  const all = [];
  let offset = 0;
  for (;;) {
    const page = await api(`/api/sessions/${S.sessionId}/photos?offset=${offset}&limit=500&sort=${encodeURIComponent(S.sortMode)}`);
    all.push(...page.photos);
    offset += page.photos.length;
    if (offset >= page.total || page.photos.length === 0) break;
  }
  S.photos = all;
  S.current = 0;
  refreshCounts();
  let resumeView = "grid";
  if (S.resumedFor !== S.sessionId) {
    S.resumedFor = S.sessionId;
    try {
      const state = resumeState || (await api(`/api/sessions/${S.sessionId}`));
      if (state.current_pid) {
        const idx = all.findIndex((ph) => ph.pid === state.current_pid);
        if (idx >= 0) S.current = idx;
      }
      if (["grid", "loupe", "compare"].includes(state.view)) resumeView = state.view;
      if (Array.isArray(state.selected_pids)) {
        const existing = new Set(all.map((ph) => ph.pid));
        S.selected = new Set(state.selected_pids.filter((pid) => existing.has(pid)));
      }
      refreshCounts();
    } catch { /* fresh session: defaults fine */ }
  }
  setView(resumeView);
}

async function pollSession(sessionId) {
  document.body.classList.remove("deck"); // every scan starts from the transition state
  $("toolbar").hidden = true;
  $("progressWrap").hidden = false;
  for (;;) {
    const s = await api(`/api/sessions/${sessionId}`);
    $("progressLabel").textContent =
      s.status === "error" ? `Error: ${s.error}` :
      `${s.phase} ${s.done} / ${s.total}`;
    $("progressBar").value = s.total ? s.done / s.total : 0;
    if (s.status === "done" || s.status === "error") {
      $("progressWrap").hidden = s.status === "done";
      if (s.status === "error") {
        $("progressWrap").hidden = true;
        $("landing").hidden = false; // recover to the session gateway, error stays visible
        showError(`Session failed: ${s.error}`);
        return;
      }
      document.body.classList.add("deck"); // deck chrome appears only after a finished scan
      resetDeckRails();
      $("toolbar").hidden = false;
      await loadPhotos();
      showStatus(`Ready: ${S.photos.length} photos loaded.`);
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
        await pollSession(s.id);
      });
      li.appendChild(b);
      list.appendChild(li);
    }
  } catch { /* landing still usable */ }
}

function init() {
  for (const id of ["browseModal", "exportModal", "historyPanel", "cheatSheet", "safetySheet"]) initModal(id);
  initBrowse();
  initGrid();
  initExport();

  $("openFolderBtn").addEventListener("click", () => openBrowse(startSession, "Open a card folder"));
  $("landingOpenBtn").addEventListener("click", () => openBrowse(startSession, "Open a card folder"));
  $("viewGridBtn").addEventListener("click", () => setView("grid"));
  $("viewLoupeBtn").addEventListener("click", () => setView("loupe"));
  $("viewCompareBtn").addEventListener("click", () => setView("compare"));
  $("exportBtn").addEventListener("click", () => openExportPanel());
  for (const id of ["railToggle", "inspectorToggle", "lightsOutToggle", "metadataOverlayToggle"]) {
    keepNativeButtonKeys(id);
  }
  $("railToggle").addEventListener("click", () => toggleRail("rail", "railToggle"));
  $("inspectorToggle").addEventListener("click", () => toggleRail("inspector", "inspectorToggle"));
  $("lightsOutToggle").addEventListener("click", () => {
    const on = !document.body.classList.contains("lights-out");
    document.body.classList.toggle("lights-out", on);
    $("lightsOutToggle").setAttribute("aria-pressed", String(on));
  });
  $("metadataOverlayToggle").addEventListener("click", () => {
    const toggle = $("metadataOverlayToggle");
    toggle.setAttribute("aria-pressed", String(toggle.getAttribute("aria-pressed") !== "true"));
    renderCurrent();
  });
  $("helpBtn").addEventListener("click", () => openModal("cheatSheet"));
  $("cheatCloseBtn").addEventListener("click", () => closeModal("cheatSheet"));
  window.addEventListener("shotsift:loupe", () => setView("loupe"));
  window.addEventListener("shotsift:state", () => { persistState(); syncFocus(); });
  window.addEventListener("shotsift:selection", refreshCounts);
  $("sortSelect").addEventListener("change", async (e) => {
    S.sortMode = e.target.value;
    if (!S.photos.length) return; // e.g. browser form-restore before first load; loadPhotos uses sortMode
    const keepPid = currentPhoto()?.pid;
    await loadPhotos();
    if (keepPid) {
      const idx = visiblePhotos().findIndex((ph) => ph.pid === keepPid);
      if (idx >= 0) { S.current = idx; persistState(); }
    }
    if (S.view === "grid") renderGrid(true);
    else if (S.view === "loupe") renderLoupe();
    else renderCompare();
    syncFocus();
  });
  $("historyBtn").addEventListener("click", async () => {
    openModal("historyPanel");
    await refreshHistory();
  });
  $("historyCloseBtn").addEventListener("click", () => closeModal("historyPanel"));
  $("historyUndoBtn").addEventListener("click", () => undo().catch((err) => showError(err.message)));
  $("historyRedoBtn").addEventListener("click", () => redo().catch((err) => showError(err.message)));
  $("cacheClearBtn").addEventListener("click", async () => {
    if (!window.confirm("Delete all cached thumbnails/previews? Originals and ratings are untouched.")) return;
    try {
      await api("/api/cache/clear", { method: "POST", body: JSON.stringify({ kind: "all" }) });
      await refreshCacheStats();
      showStatus("Derivative cache cleared.");
    } catch (err) { showError(err.message); }
  });
  $("hintFilter").addEventListener("change", (e) => {
    S.filterHint = e.target.value; S.current = 0; renderGrid(true); syncFocus();
  });
  $("acceptAiBtn").addEventListener("click", async () => {
    if (!S.sessionId) return;
    const picks = S.photos.filter((p) => p.ai_best).length;
    if (!window.confirm(`Apply suggested ratings to ${picks} AI pick(s)? You can undo with Ctrl+Z.`)) return;
    try {
      const data = await api(`/api/sessions/${S.sessionId}/accept-ai`, { method: "POST", body: "{}" });
      applyReturned(data.photos);
      showStatus(`Applied ${picks} AI pick(s).`);
    } catch (err) { showError(err.message); }
  });
  $("finishBtn").addEventListener("click", () => openSafety("finish"));
  $("restoreBtn").addEventListener("click", () => openSafety("restore"));
  $("safetyCloseBtn").addEventListener("click", () => closeModal("safetySheet"));
  $("safetyConfirmBtn").addEventListener("click", () => runSafety().catch((e) => showError(e.message)));
  $("safetyRestoreBtn").addEventListener("click", () => openSafety("restore"));

  installKeys((e) => {
    if (e.key === "Escape") {
      closeActiveModal();
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && e.shiftKey) { e.preventDefault(); redo().catch((err) => showError(err.message)); return; }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); undo().catch((err) => showError(err.message)); return; }
    if (!S.sessionId) return;
    const k = e.key;
    if (k >= "1" && k <= "5") { act("rate", Number(k)).catch((err) => showError(err.message)); }
    else if (k === "0" || k.toLowerCase() === "x") { if (k !== "X" || !e.shiftKey) act("reject").catch((err) => showError(err.message)); }
    else if (k.toLowerCase() === "u") { act("clear").catch((err) => showError(err.message)); }
    else if (k === "ArrowRight" || k === "ArrowDown") {
      e.preventDefault();
      if (e.shiftKey && S.view === "grid") extendSelection(1);
      else move(1);
    }
    else if (k === "ArrowLeft" || k === "ArrowUp") {
      e.preventDefault();
      if (e.shiftKey && S.view === "grid") extendSelection(-1);
      else move(-1);
    }
    else if (k.toLowerCase() === "g") setView("grid");
    else if (k === " " && S.view === "grid") {
      e.preventDefault();
      const photo = currentPhoto();
      if (photo) {
        if (S.selected.has(photo.pid)) S.selected.delete(photo.pid);
        else S.selected.add(photo.pid);
        if (S.anchorIndex == null) S.anchorIndex = S.current;
        renderGrid(true); persistState();
      }
    }
    else if (k.toLowerCase() === "l" || k === " ") { e.preventDefault(); setView("loupe"); }
    else if (k.toLowerCase() === "c") setView("compare");
    else if (k.toLowerCase() === "z") toggleZoom();
    else if (k.toLowerCase() === "a") { const cb = $("autoAdvance"); cb.checked = !cb.checked; }
    else if (k === "?") { if ($("cheatSheet").hidden) openModal("cheatSheet"); else closeModal("cheatSheet"); }
  });

  refreshRecent();
  refreshCacheStats();
  const folderParam = new URLSearchParams(location.search).get("folder");
  if (folderParam) startSession(folderParam).catch((e) => showError(e.message));
}

init();
