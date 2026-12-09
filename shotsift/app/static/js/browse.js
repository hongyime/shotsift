// Folder browser modal (SPEC T12): removable roots first, path entry, up/open.
import { api, el, S } from "./api.js";

let currentPath = null;

async function load(path) {
  const data = await api(`/api/browse?path=${encodeURIComponent(path || "")}`);
  currentPath = data.path;
  document.getElementById("browsePathInput").value = data.path;
  document.getElementById("browseUpBtn").disabled = !data.parent;

  const roots = document.getElementById("browseRoots");
  roots.replaceChildren();
  for (const root of data.roots) {
    const b = el("button", root);
    b.type = "button";
    b.addEventListener("click", () => load(root));
    roots.appendChild(b);
  }
  const list = document.getElementById("browseEntries");
  list.replaceChildren();
  for (const entry of data.entries) {
    const li = el("li", entry.is_dir ? "📁 " : "", null);
    li.appendChild(document.createTextNode(entry.name)); // text only (V12)
    li.addEventListener("click", () => { if (entry.is_dir) load(entry.path); });
    list.appendChild(li);
  }
}

export function openBrowse(onPick, title) {
  S.browseTarget = onPick;
  if (title) document.getElementById("browseTitle").textContent = title;
  document.getElementById("browseModal").hidden = false;
  load(currentPath || "").catch((e) => alert(e.message));
}

export function closeBrowse() {
  document.getElementById("browseModal").hidden = true;
  S.browseTarget = null;
}

export function initBrowse() {
  document.getElementById("browseCancelBtn").addEventListener("click", closeBrowse);
  document.getElementById("browseUpBtn").addEventListener("click", async () => {
    try {
      const data = await api(`/api/browse?path=${encodeURIComponent(currentPath || "")}`);
      if (data.parent) load(data.parent);
    } catch (e) { alert(e.message); }
  });
  document.getElementById("browsePathInput").addEventListener("change", (e) => load(e.target.value));
  document.getElementById("browseOpenBtn").addEventListener("click", () => {
    const path = document.getElementById("browsePathInput").value.trim();
    const target = S.browseTarget;
    closeBrowse();
    if (target && path) target(path);
  });
}
