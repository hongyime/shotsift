// ShotSift UI — vanilla JS, no build step. Untrusted data only via textContent.
"use strict";

const $ = (sel) => document.querySelector(sel);
const POLL_MS = 1000;
let pollTimer = null;
let currentJob = null;
let currentFrames = [];

class AuthError extends Error {}

async function api(path, options = {}) {
  const resp = await fetch(path, { credentials: "same-origin", ...options });
  if (resp.status === 401 && path !== "/api/session") throw new AuthError("Sign in required.");
  if (!resp.ok) {
    let detail = resp.statusText;
    try { detail = (await resp.json()).detail || detail; } catch (_) { /* not JSON */ }
    if (typeof detail !== "string") detail = "Request failed (" + resp.status + ").";
    throw new Error(detail);
  }
  if (resp.status === 204) return null;
  return resp.json();
}

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children) if (child) node.append(child);
  return node;
}

function show(view) {
  for (const id of ["view-signin", "view-home", "view-job"]) $("#" + id).hidden = id !== view;
}

function stopPolling() { if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; } }

function handleError(err, target) {
  if (err instanceof AuthError) { showSignin(); return; }
  if (target) target.textContent = err.message;
  else console.error(err);
}

// ---------- session ----------
async function showSignin() {
  stopPolling();
  show("view-signin");
  $("#signout").hidden = true;
  $("#token").focus();
}

$("#signin-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("#signin-error").textContent = "";
  try {
    await api("/api/session", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token: $("#token").value }),
    });
    $("#token").value = "";
    $("#signout").hidden = false;
    route();
  } catch (err) {
    $("#signin-error").textContent = err.message;
  }
});

$("#signout").addEventListener("click", async () => {
  await api("/api/session", { method: "DELETE" }).catch(() => {});
  showSignin();
});

// ---------- home ----------
const fileInput = $("#file-input");
const dropzone = $("#dropzone");

function updateFileCount() {
  const n = fileInput.files.length;
  $("#file-count").textContent = n ? n + (n === 1 ? " photo selected" : " photos selected") : "";
  $("#upload-btn").disabled = n === 0;
}
fileInput.addEventListener("change", updateFileCount);
for (const type of ["dragenter", "dragover"]) {
  dropzone.addEventListener(type, (e) => { e.preventDefault(); dropzone.classList.add("over"); });
}
for (const type of ["dragleave", "drop"]) {
  dropzone.addEventListener(type, (e) => { e.preventDefault(); dropzone.classList.remove("over"); });
}
dropzone.addEventListener("drop", (e) => {
  if (e.dataTransfer && e.dataTransfer.files.length) {
    fileInput.files = e.dataTransfer.files;
    updateFileCount();
  }
});

$("#upload-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const files = fileInput.files;
  if (!files.length) return;
  const form = new FormData();
  form.append("name", $("#event-name").value);
  for (const file of files) form.append("files", file, file.name);

  const progress = $("#upload-progress");
  const status = $("#upload-status");
  const button = $("#upload-btn");
  progress.hidden = false; progress.value = 0; button.disabled = true;
  status.textContent = "Uploading " + files.length + " photo(s)…";

  const xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/jobs");
  xhr.upload.addEventListener("progress", (e) => {
    if (e.lengthComputable) progress.value = Math.round((e.loaded / e.total) * 100);
  });
  xhr.addEventListener("load", () => {
    progress.hidden = true;
    let body = {};
    try { body = JSON.parse(xhr.responseText); } catch (_) { /* ignore */ }
    if (xhr.status === 401) { showSignin(); return; }
    if (xhr.status !== 202) {
      status.textContent = "Upload failed: " + (typeof body.detail === "string" ? body.detail : xhr.status);
      button.disabled = false;
      return;
    }
    status.textContent = "";
    $("#upload-form").reset();
    updateFileCount();
    location.hash = "#/events/" + body.id;
  });
  xhr.addEventListener("error", () => {
    progress.hidden = true; button.disabled = false;
    status.textContent = "Upload failed: network error.";
  });
  xhr.send(form);
});

function formatDate(iso) {
  const d = new Date(iso);
  return isNaN(d) ? iso : d.toLocaleString();
}

async function renderHome() {
  stopPolling();
  show("view-home");
  try {
    const jobs = await api("/api/jobs");
    const list = $("#job-list");
    list.replaceChildren();
    $("#jobs-empty").hidden = jobs.length > 0;
    for (const job of jobs) {
      const picks = job.summary && job.summary.keeper_count !== undefined
        ? job.summary.keeper_count + " picks · " : "";
      list.append(el("li", {}, el("a", { href: "#/events/" + job.id },
        el("span", {}, el("strong", { text: job.name }), el("br"),
          el("span", { class: "job-meta", text: picks + job.upload_count + " photos · " + formatDate(job.created_at) })),
        el("span", { class: "pill " + job.status, text: job.status }))));
    }
  } catch (err) { handleError(err, $("#upload-status")); }
}

// ---------- job ----------
function stat(label, value) {
  return el("div", {}, el("dt", { text: label }), el("dd", { text: String(value) }));
}

function renderJobHeader(job) {
  $("#job-title").textContent = job.name;
  const pill = $("#job-status");
  pill.textContent = job.status;
  pill.className = "pill " + job.status;
  const s = job.summary || {};
  const stats = $("#job-stats");
  stats.replaceChildren(stat("Photos", job.upload_count));
  if (job.status === "done") {
    stats.append(stat("Picks", s.keeper_count ?? 0));
    if (s.unreadable_frame_count) stats.append(stat("Unreadable", s.unreadable_frame_count));
  }
  const msg = $("#job-message");
  msg.replaceChildren();
  if (job.status === "queued" || job.status === "processing") {
    msg.append(el("span", { class: "spinner", "aria-hidden": "true" }), "Culling " + job.upload_count + " photo(s)…");
  } else if (job.status === "failed") {
    msg.textContent = job.error || "Processing failed.";
  }
  $("#job-toolbar").hidden = job.status !== "done";
  $("#key-hint").hidden = job.status !== "done";
  $("#export-link").href = "/api/jobs/" + job.id + "/export.zip";
}

function starControl(frame) {
  const wrap = el("div", { class: "stars", role: "group", "aria-label": "Rating for " + frame.original_name });
  for (let n = 1; n <= 5; n++) {
    const on = n <= frame.effective_rating;
    wrap.append(el("button", {
      type: "button", class: "star" + (on ? " on" : ""),
      "aria-label": "Rate " + n + (n === 1 ? " star" : " stars"),
      "aria-pressed": n === frame.effective_rating ? "true" : "false",
      text: on ? "★" : "☆",
      onclick: () => setRating(frame, n === frame.effective_rating ? 0 : n),
    }));
  }
  if (frame.override_rating !== null) {
    wrap.append(el("span", { class: "overridden", text: "edited" }),
      el("button", { type: "button", class: "reset", text: "Reset",
        "aria-label": "Reset rating for " + frame.original_name, onclick: () => setRating(frame, null) }));
  }
  return wrap;
}

function frameCard(frame) {
  const image = frame.preview_url
    ? el("img", { src: frame.preview_url, alt: "Preview of " + frame.original_name, loading: "lazy" })
    : el("div", { class: "noimg", text: "No preview" });
  const meta = "score " + frame.keeper_score.toFixed(2) + " · faces " + frame.face_count
    + " · AI " + frame.star_rating + "★";
  const rejected = frame.effective_rating === 0;
  return el("article", {
    class: "card" + (frame.is_best ? " best" : "") + (rejected ? " rejected" : ""),
    "data-frame-id": frame.id, tabindex: "0", "aria-label": frame.original_name,
    onclick: (e) => { if (!e.target.closest("button")) e.currentTarget.focus(); },
  },
    image,
    frame.is_best ? el("span", { class: "badge", text: "Best" }) : null,
    frame.blink ? el("span", { class: "badge blink", text: "Blink" }) : null,
    el("div", { class: "card-body" },
      el("div", { class: "card-name", text: frame.original_name }),
      el("div", { class: "card-actions" },
        starControl(frame),
        el("button", {
          type: "button", class: "reject", "aria-label": "Reject " + frame.original_name,
          "aria-pressed": rejected ? "true" : "false", text: rejected ? "Rejected" : "Reject",
          onclick: () => setRating(frame, rejected ? null : 0),
        })),
      el("div", { class: "card-meta", text: meta })));
}

function updateExportControls() {
  if (!currentJob) return;
  const min = Number($("#min-rating").value);
  const n = currentFrames.filter((f) => f.effective_rating >= min).length;
  $("#export-count").textContent = n + (n === 1 ? " photo" : " photos");
  const link = $("#export-photos-link");
  link.href = "/api/jobs/" + currentJob.id + "/export-photos.zip?min_rating=" + min;
  link.classList.toggle("disabled", n === 0);
  link.setAttribute("aria-disabled", n === 0 ? "true" : "false");
}

function renderFrames() {
  updateExportControls();
  const picksOnly = $("#picks-only").checked;
  const container = $("#bursts");
  container.replaceChildren();
  const groups = new Map();
  for (const f of currentFrames) {
    if (picksOnly && !f.is_best) continue;
    if (!groups.has(f.burst_id)) groups.set(f.burst_id, []);
    groups.get(f.burst_id).push(f);
  }
  if (!groups.size) {
    container.append(el("p", { class: "muted", text: picksOnly ? "No picks in this event." : "No frames." }));
    return;
  }
  // Real bursts get their own row; single shots share one grid so nothing wastes a whole row.
  const section = (title, frames) => el("section", { class: "burst", "aria-label": title },
    el("h2", { text: title }), el("div", { class: "grid" }, ...frames.map(frameCard)));
  const singles = [];
  let index = 0;
  for (const frames of groups.values()) {
    if (frames.length === 1) { singles.push(frames[0]); continue; }
    index += 1;
    container.append(section("Burst " + index + " · " + frames.length + " frames", frames));
  }
  if (singles.length) {
    container.append(section("Single shots · " + singles.length + (singles.length === 1 ? " photo" : " photos"),
      singles));
  }
}

async function setRating(frame, rating, focusCard = false) {
  try {
    const updated = await api("/api/jobs/" + currentJob.id + "/frames/" + frame.id, {
      method: "PATCH", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rating }),
    });
    currentFrames = currentFrames.map((f) => (f.id === updated.id ? updated : f));
    renderFrames();
    const card = document.querySelector('[data-frame-id="' + updated.id + '"]');
    if (!card) return;
    const target = focusCard ? card
      : card.querySelector('.star[aria-pressed="true"]') || card.querySelector(".reject");
    target.focus();
  } catch (err) { handleError(err, $("#job-message")); }
}

// Quick cull: 1–5 rate, 0 / X reject, arrows move between photos.
$("#bursts").addEventListener("keydown", (event) => {
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  const card = event.target.closest("article.card");
  if (!card) return;
  const frame = currentFrames.find((f) => String(f.id) === card.dataset.frameId);
  if (!frame) return;
  const key = event.key;
  if (/^[1-5]$/.test(key)) {
    event.preventDefault();
    setRating(frame, Number(key), true);
  } else if (key === "0" || key === "x" || key === "X") {
    event.preventDefault();
    setRating(frame, 0, true);
  } else if (["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp"].includes(key)) {
    event.preventDefault();
    const cards = [...document.querySelectorAll("#bursts article.card")];
    const step = key === "ArrowRight" || key === "ArrowDown" ? 1 : -1;
    const next = cards[cards.indexOf(card) + step];
    if (next) next.focus();
  }
});
$("#min-rating").addEventListener("change", updateExportControls);

async function renderJob(jobId) {
  stopPolling();
  show("view-job");
  try {
    const job = await api("/api/jobs/" + jobId);
    currentJob = job;
    renderJobHeader(job);
    if (job.status === "queued" || job.status === "processing") {
      $("#bursts").replaceChildren();
      pollTimer = setTimeout(() => renderJob(jobId), POLL_MS);
      return;
    }
    currentFrames = job.status === "done" ? await api("/api/jobs/" + jobId + "/frames") : [];
    if (job.status === "done") {
      const sizes = new Map();
      for (const f of currentFrames) sizes.set(f.burst_id, (sizes.get(f.burst_id) || 0) + 1);
      const bursts = [...sizes.values()].filter((n) => n > 1).length;
      $("#job-stats").append(stat("Bursts", bursts), stat("Single shots", [...sizes.values()].filter((n) => n === 1).length));
    }
    renderFrames();
  } catch (err) {
    $("#job-title").textContent = "Event";
    $("#job-toolbar").hidden = true;
    $("#key-hint").hidden = true;
    $("#bursts").replaceChildren();
    handleError(err, $("#job-message"));
  }
}

$("#picks-only").addEventListener("change", renderFrames);
$("#delete-job").addEventListener("click", async () => {
  if (!currentJob) return;
  if (!confirm("Delete \"" + currentJob.name + "\" and all its photos from this server?")) return;
  try {
    await api("/api/jobs/" + currentJob.id, { method: "DELETE" });
    location.hash = "#/";
  } catch (err) { handleError(err, $("#job-message")); }
});

// ---------- routing ----------
async function route() {
  const match = location.hash.match(/^#\/events\/([0-9a-f]{32})$/);
  if (match) renderJob(match[1]);
  else renderHome();
}

async function boot() {
  try {
    const session = await api("/api/session");
    $("#signout").hidden = !session.auth_required || !session.authenticated;
    if (session.auth_required && !session.authenticated) { showSignin(); return; }
  } catch (err) { console.error(err); }
  route();
}

window.addEventListener("hashchange", route);
boot();
