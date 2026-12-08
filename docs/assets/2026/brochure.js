"use strict";

// Links, summaries and PDF references also work without this enhancement.
const one = (selector, root = document) => root.querySelector(selector);
const all = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const motion = matchMedia("(prefers-reduced-motion: reduce)");

function appear(node) {
  if (!motion.matches && node.animate) {
    node.animate(
      [{ opacity: 0.3, transform: "translateY(5px)" }, { opacity: 1, transform: "none" }],
      { duration: 180, easing: "ease-out" }
    );
  }
}

for (const el of all("[data-js]")) el.hidden = false;
// One choice (Tous, GAF or GAM) is shared by the home page and the level lists.
const FILTER_KEY = "ufolep-discipline";
const filterButtons = all("[data-filter]");
const filters = filterButtons.map(button => button.dataset.filter);
function storedFilter() {
  // Storage can be blocked by the browser. The choice then lasts for this page only.
  try { return localStorage.getItem(FILTER_KEY); } catch { return null; }
}
function applyFilter(name, animate) {
  for (const button of filterButtons) button.setAttribute("aria-pressed", String(button.dataset.filter === name));
  for (const card of all("[data-disc]")) {
    card.hidden = name !== "Tous" && !card.dataset.disc.split(" ").includes(name);
    if (!card.hidden && animate) appear(card);
  }
}
function restoreFilter() {
  const name = storedFilter();
  if (filters.length) applyFilter(filters.includes(name) ? name : "Tous", false);
}
for (const button of filterButtons) {
  button.addEventListener("click", () => {
    try { localStorage.setItem(FILTER_KEY, button.dataset.filter); } catch { /* optional memory */ }
    applyFilter(button.dataset.filter, true);
  });
}
restoreFilter();
window.addEventListener("pageshow", restoreFilter);
window.addEventListener("storage", restoreFilter);
for (const details of all("details")) {
  details.addEventListener("toggle", () => {
    if (details.open) appear(details.lastElementChild);
  });
}

function normalize(text) {
  return text.toLocaleLowerCase("fr").normalize("NFD").replace(/\p{M}/gu, "")
    .replace(/œ/g, "oe").replace(/[^a-z0-9]+/g, " ").trim();
}

const entries = all("a", one("#search-index").content).map(link => ({
  link,
  tier: normalize(link.dataset.tier),
  terms: normalize(`${one("strong", link).textContent} ${one("small", link).textContent}`)
}));
const search = one("#search");
function updateSearch() {
  const terms = normalize(search.value).split(" ").filter(Boolean);
  const matches = terms.length ? entries.filter(e => terms.every(word => {
    if (word === "pr") return e.tier.startsWith("pr");
    if (/^(p[1-7]|pr[1-4]|nomade)$/.test(word)) return e.tier === word;
    return e.terms.includes(word);
  })) : [];
  const results = one("#search-results");
  results.replaceChildren();
  for (const { link } of matches.slice(0, 30)) {
    const item = document.createElement("li");
    item.append(link.cloneNode(true));
    results.append(item);
  }
  let message = "";
  if (terms.length) {
    message = matches.length ? `${matches.length} résultat${matches.length > 1 ? "s" : ""}.` : "Aucun élément trouvé.";
    if (matches.length > 30) message += " Les 30 premiers sont affichés. Précisez votre recherche.";
  }
  one("#search-status").textContent = message;
}
search.addEventListener("input", updateSearch);
window.addEventListener("pageshow", updateSearch);

function revealTarget() {
  const target = document.getElementById(location.hash.slice(1));
  if (target?.classList.contains("element-link")) {
    target.closest("details").open = true;
    requestAnimationFrame(() => { target.focus({ preventScroll: true }); target.scrollIntoView({ block: "center" }); });
  } else if (target?.classList.contains("board")) {
    one(".element-list", target).open = true;
  }
}
window.addEventListener("hashchange", revealTarget);
for (const shortcut of all(".arche-nav a")) {
  shortcut.addEventListener("click", () => { one(".element-list", document.getElementById(shortcut.hash.slice(1))).open = true; });
}
revealTarget();

// Keep the preview in its own column. It never covers another element or
// takes keyboard focus. Narrow screens show the same pictures in the list.
const wide = matchMedia("(min-width: 55rem)");
function inspect(entry) {
  const list = entry.closest(".element-list");
  const preview = one(".element-inspector", list);
  if (wide.matches && list.open && (preview.hidden || preview.dataset.entry !== entry.id)) {
    one(".is-previewed", list)?.classList.remove("is-previewed");
    entry.classList.add("is-previewed");
    const art = one(".inspector-art", preview);
    if (entry.hasAttribute("data-drawing")) {
      const image = new Image();
      image.alt = "";
      image.src = entry.href;
      art.replaceChildren(image);
    } else {
      art.textContent = "Cet élément n’a pas de dessin dans la brochure.";
    }
    const ref = one(".element-number", entry)?.textContent;
    one("figcaption", preview).replaceChildren(one(".element-tier", entry).cloneNode(true),
      ` ${ref ? ref + " — " : ""}${entry.dataset.title}`);
    preview.dataset.entry = entry.id;
    preview.hidden = false;
  }
}
for (const list of all(".element-list")) {
  const showCurrent = () => inspect(one(".is-previewed", list) ?? one(".element-link", list));
  list.addEventListener("toggle", showCurrent);
  list.addEventListener("pointerover", event => {
    const entry = event.target.closest(".element-link");
    if (entry && event.pointerType !== "touch") inspect(entry);
  });
  list.addEventListener("focusin", event => {
    const entry = event.target.closest(".element-link");
    if (entry) inspect(entry);
  });
  wide.addEventListener("change", showCurrent);
  showCurrent();
}

const viewer = one("#viewer");
const viewport = one(".viewer-scroll", viewer);
const canvas = one(".viewer-canvas", viewer);
const picture = one("img", canvas);
let activeLink;
let enlarged;

function sizePicture() {
  if (viewer.open && picture.naturalWidth && picture.complete) {
    const fit = Math.min(viewport.clientWidth, viewport.clientHeight * picture.naturalWidth / picture.naturalHeight);
    const width = enlarged ? Math.max(fit * 2, Math.min(3000, picture.naturalWidth)) : fit;
    canvas.style.width = `${width}px`;
    canvas.style.marginTop = `${Math.max(0, (viewport.clientHeight - canvas.offsetHeight) / 2)}px`;
    viewport.scrollTo({
      left: (canvas.offsetWidth - viewport.clientWidth) / 2,
      top: (canvas.offsetHeight - viewport.clientHeight) / 2
    });
    one("#zoom").textContent = enlarged ? "Vue entière" : "Agrandir";
  }
}

picture.addEventListener("load", sizePicture);
window.addEventListener("resize", sizePicture);
one("#zoom").addEventListener("click", () => { enlarged = !enlarged; sizePicture(); });
one("#close-viewer").addEventListener("click", () => viewer.close());
viewer.addEventListener("close", () => activeLink?.focus({ preventScroll: true }));
viewer.addEventListener("click", event => {
  if (event.target === viewer) {
    const r = viewer.getBoundingClientRect();
    if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) viewer.close();
  }
});
document.addEventListener("click", event => {
  const link = event.target.closest("a[data-view]");
  if (link && viewer.showModal && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
    event.preventDefault();
    activeLink = link;
    const title = link.dataset.title;
    const badge = one(".element-tier", link);
    const viewerTier = one("#viewer-tier");
    viewerTier.hidden = !badge;
    if (badge) {
      viewerTier.textContent = badge.textContent;
      viewerTier.dataset.tier = badge.dataset.tier;
      viewerTier.title = badge.title;
    }
    one("#viewer-title").textContent = title;
    one("#viewer-source").href = link.dataset.source;
    picture.alt = `Illustration de la brochure : ${title}`;
    viewer.classList.toggle("element-viewer", link.hasAttribute("data-drawing"));
    enlarged = false;
    picture.src = link.href;
    viewer.showModal();
    sizePicture();
    appear(viewer);
  }
});

let closedBeforePrint = [];
window.addEventListener("beforeprint", () => {
  closedBeforePrint = all("details:not([open])");
  for (const detail of closedBeforePrint) detail.open = true;
});
window.addEventListener("afterprint", () => {
  for (const detail of closedBeforePrint) detail.open = false;
});
