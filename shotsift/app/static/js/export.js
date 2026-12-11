// Export panel (SPEC T16/T18-T20): dest picker, options, single-source docs (V9).
import { api, el, S } from "./api.js";
import { openBrowse } from "./browse.js";

export async function refreshEstimate() {
  const target = document.getElementById("exportEstimate");
  if (!target || !S.sessionId) return;
  try {
    const qs = new URLSearchParams({
      session_id: String(S.sessionId),
      min_rating: document.getElementById("exportMinRating").value,
      kinds: document.getElementById("exportKinds").value,
      resolve_mode: document.getElementById("exportResolveMode").value,
    });
    const est = await api(`/api/export-estimate?${qs}`);
    const mb = (n) => `${(n / 1048576).toFixed(1)} MB`;
    target.textContent =
      `Estimate: ${est.photos} photo(s) · ${est.files_by_kind.raw || 0} RAW · ` +
      `${est.files_by_kind.jpeg || 0} JPEG · ${est.tiff_count} TIFF (~${mb(est.tiff_estimated_bytes)}) · ` +
      `${mb(est.source_bytes)} source`;
  } catch (e) {
    target.textContent = `Estimate unavailable: ${e.message}`;
  }
}

async function refreshDocs() {
  const kind = document.getElementById("exportKinds").value;
  const data = await api(`/api/export-docs?kind=${encodeURIComponent(kind)}`);
  document.getElementById("exportDocs").textContent = data.text;
}

export function initExport(closeModal) {
  document.getElementById("exportKinds").addEventListener("change", () => { refreshDocs().catch(() => {}); refreshEstimate(); });
  for (const id of ["exportMinRating", "exportResolveMode"]) {
    document.getElementById(id).addEventListener("change", () => refreshEstimate());
  }
  document.getElementById("exportDestBrowseBtn").addEventListener("click", () => {
    document.getElementById("exportModal").hidden = true;
    openBrowse((path) => {
      document.getElementById("exportDest").value = path;
      document.getElementById("exportModal").hidden = false;
    }, "Choose export destination");
  });
  document.getElementById("exportCancelBtn").addEventListener("click", () => {
    document.getElementById("exportModal").hidden = true;
  });
  document.getElementById("exportStartBtn").addEventListener("click", async () => {
    const status = document.getElementById("exportStatus");
    const bar = document.getElementById("exportProgress");
    const startBtn = document.getElementById("exportStartBtn");
    startBtn.disabled = true; // V30: server also 409s a concurrent export to this dest
    status.textContent = "";
    try {
      const job = await api("/api/exports", {
        method: "POST",
        body: JSON.stringify({
          session_id: S.sessionId,
          dest: document.getElementById("exportDest").value.trim(),
          event_name: document.getElementById("exportEvent").value.trim() || S.eventName || "event",
          min_rating: Number(document.getElementById("exportMinRating").value),
          kinds: document.getElementById("exportKinds").value,
          resolve_mode: document.getElementById("exportResolveMode").value,
          xmp: document.getElementById("exportXmp").checked,
        }),
      });
      bar.hidden = false;
      const timer = window.setInterval(async () => {
        try {
          const cur = await api(`/api/exports/${job.id}`);
          bar.max = cur.total || 1;
          bar.value = cur.done || 0;
          if (cur.status === "done") {
            window.clearInterval(timer);
            startBtn.disabled = false;
            const r = cur.result || {};
            status.textContent = `Exported ${r.exported} files to ${r.event_dir}` +
              ((r.failures || []).length ? ` — ${r.failures.length} failure(s): ` +
                r.failures.map((f) => `${f.file}: ${f.error}`).join("; ") : "");
          } else if (cur.status === "error") {
            window.clearInterval(timer);
            startBtn.disabled = false;
            status.textContent = `Export failed: ${cur.error}`;
          } else {
            status.textContent = `Exporting ${cur.done}/${cur.total} ${cur.current || ""}`;
          }
        } catch (e) { window.clearInterval(timer); startBtn.disabled = false; status.textContent = e.message; }
      }, 400);
    } catch (e) {
      startBtn.disabled = false;
      status.textContent = e.message;
    }
    void el;
  });
  return closeModal;
}

export async function openExportPanel() {
  document.getElementById("exportEvent").value = S.eventName || "";
  document.getElementById("exportModal").hidden = false;
  await refreshDocs().catch(() => {});
  await refreshEstimate();
}
