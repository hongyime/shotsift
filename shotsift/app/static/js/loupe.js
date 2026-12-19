// Loupe view (SPEC T14): big preview, Z zoom, auto-advance.
import { pidUrl, prefetchNeighbours, S, visiblePhotos } from "./api.js";

export function renderLoupe() {
  const list = visiblePhotos();
  const photo = list[S.current];
  const img = document.getElementById("loupeImg");
  document.getElementById("loupeView").hidden = false;
  if (!photo) { img.alt = "no photo"; return; }
  img.src = pidUrl(S.sessionId, photo.pid, "preview");
  img.alt = photo.name + " preview";
  img.onerror = () => { img.removeAttribute("src"); img.alt = "no preview"; };
  prefetchNeighbours([S.current - 3, S.current - 2, S.current - 1, S.current + 1, S.current + 2, S.current + 3]);
}

export function toggleZoom() {
  document.getElementById("loupeMain").classList.toggle("zoomed");
}
