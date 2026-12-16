// Loupe view (SPEC T14): big preview + filmstrip, Z zoom, auto-advance.
import { el, pidUrl, prefetchNeighbours, S, visiblePhotos } from "./api.js";
import { starsText } from "./grid.js";

export function renderLoupe() {
  const list = visiblePhotos();
  const photo = list[S.current];
  const wrap = document.getElementById("loupeMain");
  const img = document.getElementById("loupeImg");
  document.getElementById("loupeView").hidden = false;
  if (!photo) { img.alt = "no photo"; return; }
  img.src = pidUrl(S.sessionId, photo.pid, "preview");
  img.alt = photo.name + " preview";
  img.onerror = () => { img.removeAttribute("src"); img.alt = "no preview"; };

  const meta = document.getElementById("loupeMeta");
  meta.replaceChildren();
  meta.appendChild(document.createTextNode(
    `${photo.name} · ${photo.kind} · ${photo.make || ""} ${photo.model || ""} · ` +
    `${photo.captured_at || "no capture time"} · rating ${starsText(photo.rating)}` +
    (photo.ai_hint ? ` · AI: ${photo.ai_hint}` : "") + (photo.rejected ? " · rejected" : "")));

  const strip = document.getElementById("filmstrip");
  strip.replaceChildren();
  const WINDOW = 30; // V31: filmstrip thumbnails bounded regardless of photo count
  const lo = Math.max(0, S.current - WINDOW);
  const hi = Math.min(list.length - 1, S.current + WINDOW);
  for (let i = lo; i <= hi; i++) {
    const p = list[i];
    const t = el("button", null, "filmstripItem" + (i === S.current ? " current" : ""));
    t.type = "button";
    t.setAttribute("aria-label", `View ${p.name}`);
    const thumb = el("img", null);
    thumb.alt = p.name + " thumbnail";
    thumb.src = pidUrl(S.sessionId, p.pid, "thumb");
    thumb.onerror = () => t.remove();
    t.addEventListener("click", () => {
      S.current = i;
      window.dispatchEvent(new CustomEvent("shotsift:state"));
      renderLoupe();
    });
    t.appendChild(thumb);
    strip.appendChild(t);
  }
  prefetchNeighbours([S.current - 3, S.current - 2, S.current - 1, S.current + 1, S.current + 2, S.current + 3]);
}

export function toggleZoom() {
  document.getElementById("loupeMain").classList.toggle("zoomed");
}
