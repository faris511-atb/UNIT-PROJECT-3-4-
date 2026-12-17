// The big screen on the home page: shows each movie for a few seconds, the posters below pick one.
// Without JavaScript the first movie stays on the screen and everything still works.

const theater = document.querySelector("[data-theater]");
const slides = theater ? [...theater.querySelectorAll("[data-slide]")] : [];

if (slides.length) {
  const picks = [...theater.querySelectorAll("[data-pick]")];
  const progress = theater.querySelector("[data-progress]");
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const SHOW_MS = 7000;
  let current = 0;
  let timer = null;
  let started = 0;
  let paused = false;

  function show(index, fromUser = false) {
    current = (index + slides.length) % slides.length;
    slides.forEach((slide, i) => {
      const on = i === current;
      slide.classList.toggle("is-active", on);
      slide.toggleAttribute("aria-hidden", !on);
      slide.querySelectorAll("a").forEach((a) => { a.tabIndex = on ? 0 : -1; });
    });
    picks.forEach((pick, i) => {
      pick.classList.toggle("is-active", i === current);
      pick.setAttribute("aria-selected", i === current ? "true" : "false");
    });
    if (fromUser) picks[current]?.scrollIntoView({ block: "nearest", inline: "center", behavior: calm ? "auto" : "smooth" });
    restart();
  }

  function restart() {
    started = performance.now();
    if (progress) {
      progress.style.transition = "none";
      progress.style.transform = "scaleX(0)";
    }
    if (calm) return;
    clearTimeout(timer);
    if (!paused) schedule(SHOW_MS);
  }

  function schedule(ms) {
    clearTimeout(timer);
    timer = setTimeout(() => show(current + 1), ms);
    if (progress) {
      requestAnimationFrame(() => {
        progress.style.transition = `transform ${ms}ms linear`;
        progress.style.transform = "scaleX(1)";
      });
    }
  }

  picks.forEach((pick, i) => pick.addEventListener("click", () => show(i, true)));
  // arrow keys on the posters
  theater.querySelector(".reel")?.addEventListener("keydown", (event) => {
    if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      event.preventDefault();
      show(current + (event.key === "ArrowRight" ? 1 : -1), true);
      picks[current].focus();
    }
  });

  // pointing at the screen pauses it (to read or click a time)
  const screen = theater.querySelector("[data-screen]");
  screen.addEventListener("mouseenter", () => {
    paused = true;
    clearTimeout(timer);
    if (progress) {
      const done = Math.min(1, (performance.now() - started) / SHOW_MS);
      progress.style.transition = "none";
      progress.style.transform = `scaleX(${done})`;
    }
  });
  screen.addEventListener("mouseleave", () => {
    paused = false;
    if (calm) return;
    const left = Math.max(1200, SHOW_MS - (performance.now() - started));
    started = performance.now() - (SHOW_MS - left);
    schedule(left);
  });

  // start after the opening (lights down, projector on)
  setTimeout(() => show(0), calm ? 0 : 1800);
}
