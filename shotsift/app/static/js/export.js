// Export panel (SPEC T16/T18-T20): dest picker, options, single-source docs (V9).
import { api, el, S } from "./api.js";
import { openBrowse } from "./browse.js";

async function refreshDocs() {
  const kind = document.getElementById("exportKinds").value;
  const data = await api(`/api/export-docs?kind=${encodeURIComponent(kind)}`);
  document.getElementById("exportDocs").textContent = data.text;
}

export function initExport(closeModal) {
  document.getElementById("exportKinds").addEventListener("change", () => refreshDocs().catch(() => {}));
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
            const r = cur.result || {};
            status.textContent = `Exported ${r.exported} files to ${r.event_dir}` +
              ((r.failures || []).length ? ` — ${r.failures.length} failure(s): ` +
                r.failures.map((f) => `${f.file}: ${f.error}`).join("; ") : "");
          } else if (cur.status === "error") {
            window.clearInterval(timer);
            status.textContent = `Export failed: ${cur.error}`;
          } else {
            status.textContent = `Exporting ${cur.done}/${cur.total} ${cur.current || ""}`;
          }
        } catch (e) { window.clearInterval(timer); status.textContent = e.message; }
      }, 400);
    } catch (e) {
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
}
