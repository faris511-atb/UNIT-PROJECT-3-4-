// The light / dark switch. The choice is kept in localStorage and in a cookie, so the server
// puts the right theme on <html> before the page is drawn (no flash) on every page.
// Texts: gettext() / interpolate() from Django's JavaScript catalog (/jsi18n/, loaded in base.html)
(function () {
  const root = document.documentElement;
  function save(theme) {
    try { localStorage.setItem("theme", theme); } catch (e) { /* private mode */ }
    document.cookie = "theme=" + theme + "; path=/; max-age=31536000; SameSite=Lax";
  }
  document.addEventListener("click", function (event) {
    const button = event.target.closest("[data-theme-toggle]");
    if (!button) return;
    const next = root.dataset.theme === "light" ? "dark" : "light";
    root.dataset.theme = next;
    button.setAttribute("aria-pressed", String(next === "light"));
    button.setAttribute("aria-label", next === "light" ? gettext("Switch to dark mode") : gettext("Switch to light mode"));
    save(next);
  });
})();
