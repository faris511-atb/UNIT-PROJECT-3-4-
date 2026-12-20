/*
 * The snacks step: opens the 3D counter (concession3d.js) or keeps the normal list.
 *
 * The counter opens by itself on a computer with WebGL, unless the visitor chose the list before
 * (remembered in localStorage). Phones, small screens and browsers without WebGL keep the list, which always
 * works; the button "Open the counter" is there for whoever wants to try.
 * Three.js and the counter are loaded only when the counter opens.
 */
const overlay = document.getElementById("counter3d");
const cta = document.querySelector("[data-counter-cta]");
const PREF = "cc-snacks-view";

function readPref() {
  try { return localStorage.getItem(PREF) || ""; } catch (e) { return ""; }
}
function savePref(value) {
  try { localStorage.setItem(PREF, value); } catch (e) { /* private mode: nothing to remember */ }
}

function hasWebGL() {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(window.WebGLRenderingContext && (canvas.getContext("webgl2") || canvas.getContext("webgl")));
  } catch (e) {
    return false;
  }
}

let counter = null;
let opening = null;

async function openCounter() {
  if (!overlay) return;
  overlay.hidden = false;
  document.body.classList.add("counter3d-open");
  if (counter) {
    counter.show();
    return;
  }
  if (opening) return;
  opening = (async () => {
    try {
      const { ConcessionCounter } = await import("./concession3d.js?v=4");
      const data = JSON.parse(document.getElementById("counter-data").textContent);
      counter = new ConcessionCounter(overlay, data);
      counter.show();
    } catch (error) {
      console.error(error);
      closeCounter(false);
      if (cta) cta.querySelector("small").textContent = overlay.dataset.tNowebgl;
    } finally {
      opening = null;
    }
  })();
}

function closeCounter(remember = true) {
  if (!overlay) return;
  if (counter) counter.hide();
  overlay.hidden = true;
  document.body.classList.remove("counter3d-open");
  if (remember) savePref("list");
}

if (overlay && cta) {
  const webgl = hasWebGL();
  cta.hidden = false;
  if (!webgl) {
    cta.querySelector("button").disabled = true;
    cta.querySelector("small").textContent = overlay.dataset.tNowebgl;
  }
  cta.querySelector("[data-open-counter]").addEventListener("click", () => { savePref("3d"); openCounter(); });
  overlay.querySelector("[data-close-counter]").addEventListener("click", () => closeCounter(true));
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && !overlay.hidden && counter && counter.atTop()) closeCounter(true);
  });
  const bigScreen = window.matchMedia("(min-width: 900px) and (pointer: fine)").matches;
  if (webgl && bigScreen && readPref() !== "list") openCounter();
}
