// Compare view (SPEC T15): current burst side by side; keys rate the highlighted frame.
import { el, pidUrl, S, visiblePhotos } from "./api.js";
import { starsText } from "./grid.js";

export function burstPhotos() {
  const list = visiblePhotos();
  const current = list[S.current];
  if (!current) return [];
  const burst = list.filter((p) => p.burst_id === current.burst_id);
  return burst.length > 1 ? burst : [current];
}

export function renderCompare() {
  const burst = burstPhotos();
  const row = document.getElementById("compareRow");
  row.replaceChildren();
  const WINDOW = 30; // V32: render only a bounded window around the highlighted frame
  const lo = Math.max(0, S.compareIndex - WINDOW);
  const hi = Math.min(burst.length - 1, S.compareIndex + WINDOW);
  for (let i = lo; i <= hi; i++) {
    const photo = burst[i];
    const frame = el("button", null, "compareFrame" + (i === S.compareIndex ? " highlight" : ""));
    frame.type = "button";
    frame.setAttribute("aria-label", `Select ${photo.name}`);
    const img = el("img", null);
    img.alt = photo.name + " preview";
    img.loading = "lazy";
    img.src = pidUrl(S.sessionId, photo.pid, "preview");
    img.onerror = () => { img.alt = "no preview"; };
    frame.appendChild(img);
    const label = el("div", null);
    label.appendChild(document.createTextNode(
      `${photo.name} · ${starsText(photo.rating)}${photo.ai_best ? " · AI best" : ""}${photo.rejected ? " · rejected" : ""}`));
    frame.appendChild(label);
    frame.addEventListener("click", () => {
      S.compareIndex = i;
      renderCompare();
      window.dispatchEvent(new CustomEvent("shotsift:state"));
    });
    row.appendChild(frame);
  }
  const meta = document.getElementById("compareMeta");
  meta.textContent = burst.length > 1
    ? `Burst of ${burst.length} — arrows move highlight, 1–5 rate it.${hi - lo + 1 < burst.length ? ` Showing frames ${lo + 1}–${hi + 1}.` : ""}`
    : "Single photo (no burst) — rate with 1–5.";
}
