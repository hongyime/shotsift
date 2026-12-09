// Virtualised grid (SPEC T13, V8): <=~300 cards in DOM regardless of photo count.
import { el, pidUrl, S, visiblePhotos } from "./api.js";

const CARD_W = 232, CARD_H = 210, GAP = 12, MAX_CARDS = 300;
let scrollEl, spacer;

export function starsText(rating) {
  if (!rating) return "☆☆☆☆☆";
  return "★".repeat(rating) + "☆".repeat(5 - rating);
}

function cardFor(photo, index) {
  const card = el("div", null, "card" + (index === S.current ? " focused" : "") + (photo.rejected ? " rejected" : ""));
  card.dataset.index = String(index);
  card.style.left = `${(index % cols()) * (CARD_W + GAP)}px`;
  card.style.top = `${Math.floor(index / cols()) * (CARD_H + GAP)}px`;
  card.setAttribute("tabindex", "-1");

  const img = el("img", null);
  img.alt = photo.name + " thumbnail";
  img.loading = "lazy";
  img.src = pidUrl(S.sessionId, photo.pid, "thumb");
  img.onerror = () => { img.replaceWith(el("div", "no preview", "meta")); };
  card.appendChild(img);

  const badges = el("div", null, "badges");
  badges.appendChild(el("span", photo.kind, "badge"));
  if (photo.ai_hint) badges.appendChild(el("span", photo.ai_hint, "badge hint-" + photo.ai_hint));
  if (photo.rejected) badges.appendChild(el("span", "rejected", "badge hint-Blink"));
  card.appendChild(badges);

  const stars = el("div", starsText(photo.rating), "stars");
  card.appendChild(stars);
  card.appendChild(el("div", photo.name, "meta"));
  card.addEventListener("click", () => { S.current = index; renderGrid(true); });
  card.addEventListener("dblclick", () => { S.current = index; window.dispatchEvent(new CustomEvent("shotsift:loupe")); });
  return card;
}

function cols() {
  const w = scrollEl ? scrollEl.clientWidth : 1000;
  return Math.max(1, Math.floor(w / (CARD_W + GAP)));
}

export function renderGrid(force) {
  const list = visiblePhotos();
  const c = cols();
  const rows = Math.ceil(list.length / c);
  spacer.style.height = `${rows * (CARD_H + GAP)}px`;
  spacer.style.width = `${c * (CARD_W + GAP)}px`;

  const scrollTop = scrollEl.scrollTop;
  const viewportH = scrollEl.clientHeight || 600;
  const bufferRows = 2;
  let startRow = Math.max(0, Math.floor(scrollTop / (CARD_H + GAP)) - bufferRows);
  let maxRows = Math.floor(MAX_CARDS / c);
  let endRow = Math.min(rows, startRow + Math.max(1, Math.floor(viewportH / (CARD_H + GAP)) + bufferRows * 2));
  if (endRow - startRow > maxRows) endRow = startRow + maxRows;

  spacer.replaceChildren();
  for (let i = startRow * c; i < Math.min(list.length, endRow * c); i++) {
    spacer.appendChild(cardFor(list[i], i));
  }
  if (force) { /* re-rendered at current scroll */ }
}

export function scrollToCurrent() {
  const c = cols();
  const row = Math.floor(S.current / c);
  const y = row * (CARD_H + GAP);
  if (y < scrollEl.scrollTop || y > scrollEl.scrollTop + scrollEl.clientHeight - CARD_H) {
    scrollEl.scrollTop = y;
  }
  renderGrid();
}

export function initGrid() {
  scrollEl = document.getElementById("gridScroll");
  spacer = document.getElementById("gridSpacer");
  let ticking = false;
  scrollEl.addEventListener("scroll", () => {
    if (!ticking) {
      ticking = true;
      requestAnimationFrame(() => { renderGrid(); ticking = false; });
    }
  });
  window.addEventListener("resize", () => renderGrid());
}
