// Virtualised grid (SPEC T13, V8): <=~300 cards in DOM regardless of photo count.
import { el, pidUrl, prefetchNeighbours, S, visiblePhotos } from "./api.js";

const CARD_H = 224, GAP = 12, MAX_CARDS = 300;
let scrollEl, spacer;

export function starsText(rating) {
  if (!rating) return "☆☆☆☆☆";
  return "★".repeat(rating) + "☆".repeat(5 - rating);
}

function metrics() {
  // clientWidth includes the scroll container's padding; cards are laid out in the content box.
  const style = scrollEl ? getComputedStyle(scrollEl) : null;
  const width = scrollEl
    ? Math.max(0, scrollEl.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight))
    : 1000;
  const columns = width < 480 ? 1 : Math.max(2, Math.floor(width / 224));
  return { columns, width: (width - GAP * (columns - 1)) / columns };
}

function cardFor(photo, index, layout) {
  const card = el(
    "button",
    null,
    "card" +
      (index === S.current ? " focused" : "") +
      (photo.rejected ? " rejected" : "") +
      (S.selected.has(photo.pid) ? " selected" : ""),
  );
  card.type = "button";
  card.tabIndex = index === S.current ? 0 : -1; // roving tabindex: one stop, never one per card
  card.setAttribute("aria-label", `${photo.name}, ${photo.rating || "unrated"} stars${photo.rejected ? ", rejected" : ""}`);
  card.dataset.index = String(index);
  card.dataset.pid = photo.pid;
  card.style.width = `${layout.width}px`;
  card.style.left = `${(index % layout.columns) * (layout.width + GAP)}px`;
  card.style.top = `${Math.floor(index / layout.columns) * (CARD_H + GAP)}px`;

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
  card.addEventListener("click", (ev) => {
    const list = visiblePhotos();
    if (ev.shiftKey && S.anchorIndex != null) {
      const [a, b] = [Math.min(S.anchorIndex, index), Math.max(S.anchorIndex, index)];
      S.selected = new Set(list.slice(a, b + 1).map((p) => p.pid));
    } else if (ev.ctrlKey || ev.metaKey) {
      if (S.selected.has(photo.pid)) S.selected.delete(photo.pid);
      else S.selected.add(photo.pid);
      S.anchorIndex = index;
    } else {
      S.selected = new Set();
      S.anchorIndex = index;
    }
    S.current = index;
    window.dispatchEvent(new CustomEvent("shotsift:state"));
    renderGrid(true);
  });
  card.addEventListener("dblclick", () => { S.current = index; window.dispatchEvent(new CustomEvent("shotsift:loupe")); });
  return card;
}

export function renderGrid(force) {
  const list = visiblePhotos();
  const layout = metrics();
  const c = layout.columns;
  const rows = Math.ceil(list.length / c);
  spacer.style.height = `${rows * (CARD_H + GAP)}px`;
  spacer.style.width = `${c * layout.width + (c - 1) * GAP}px`;

  const scrollTop = scrollEl.scrollTop;
  const viewportH = scrollEl.clientHeight || 600;
  const bufferRows = 2;
  let startRow = Math.max(0, Math.floor(scrollTop / (CARD_H + GAP)) - bufferRows);
  let maxRows = Math.floor(MAX_CARDS / c);
  let endRow = Math.min(rows, startRow + Math.max(1, Math.floor(viewportH / (CARD_H + GAP)) + bufferRows * 2));
  if (endRow - startRow > maxRows) endRow = startRow + maxRows;

  const hadFocus = scrollEl.contains(document.activeElement);
  spacer.replaceChildren();
  for (let i = startRow * c; i < Math.min(list.length, endRow * c); i++) {
    spacer.appendChild(cardFor(list[i], i, layout));
  }
  if (hadFocus) spacer.querySelector(".card.focused")?.focus({ preventScroll: true });
  window.dispatchEvent(new CustomEvent("shotsift:selection"));
  if (typeof requestIdleCallback === "function") {
    requestIdleCallback(() => {
      const near = [];
      for (let k = S.current - 3; k <= S.current + 6; k++) if (k >= 0 && k < list.length) near.push(k);
      prefetchNeighbours(near);
    });
  }
  if (force) { /* re-rendered at current scroll */ }
}

export function scrollToCurrent() {
  const c = metrics().columns;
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
