/*
 * The snacks step: + / - buttons for the quantity, and adding to the order without reloading the page
 * (the forms also work without JavaScript).
 */
// Texts: gettext() / interpolate() from Django's JavaScript catalog (/jsi18n/, loaded in base.html)
document.addEventListener("click", (ev) => {
  const btn = ev.target.closest("[data-qty]");
  if (!btn) return;
  const input = btn.parentElement.querySelector('input[name="quantity"]');
  const value = Math.min(parseInt(input.max, 10) || 10, Math.max(1, (parseInt(input.value, 10) || 1) + parseInt(btn.dataset.qty, 10)));
  input.value = value;
});

document.addEventListener("submit", async (ev) => {
  const form = ev.target.closest("form[data-ajax]");
  if (!form) return;
  ev.preventDefault();
  const button = form.querySelector('button[type="submit"]');
  if (button) button.disabled = true;
  try {
    const response = await fetch(form.action, { method: "POST", body: new FormData(form), headers: { "X-Requested-With": "fetch" } });
    if (!response.ok) throw new Error(response.status);
    const data = await response.json();
    document.querySelector("[data-summary]").innerHTML = data.summary;
    document.querySelector("[data-deals]").innerHTML = data.deals;
    Object.entries(data.in_cart).forEach(([id, count]) => {
      const badge = document.querySelector(`[data-in-cart="${id}"]`);
      if (!badge) return;
      badge.hidden = !count;
      badge.innerHTML = `<i class="bi bi-bag-check-fill"></i> ${count}`;
    });
    const quantity = form.querySelector('input[name="quantity"][type="number"]');
    if (quantity) quantity.value = 1;
    document.querySelector("[data-continue-text]").textContent = data.count ? gettext("Continue") : gettext("Continue without snacks");
    if (data.note) toast(data.note);
  } catch (error) {
    form.removeAttribute("data-ajax");     // something went wrong: send the form the normal way
    form.submit();
  } finally {
    if (button) button.disabled = false;
  }
});

function toast(text) {
  let el = document.querySelector(".toast");
  if (!el) {
    el = document.createElement("div");
    el.className = "toast";
    document.body.appendChild(el);
  }
  el.textContent = text;
  el.classList.add("show");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.remove("show"), 2400);
}
