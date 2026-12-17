/* The payment step: Moyasar's payment form (https://docs.moyasar.com).
// Texts: gettext() / interpolate() from Django's JavaScript catalog (/jsi18n/, loaded in base.html)
   - on_initiating: right before the card goes to Moyasar, ask the server if this booking can still be paid
     (not already paid, seats still held). The server says no -> the payment is not started.
   - on_completed: Moyasar created the payment (before 3-D Secure): tell the server its id.
   - Then Moyasar sends the customer to callback_url, where the SERVER checks the payment with Moyasar's API.
   Only public values are here (the publishable key): the secret key never leaves the server. */
(() => {
  const dataTag = document.getElementById("moyasar-data");
  if (!dataTag) return;
  const data = JSON.parse(dataTag.textContent);
  const csrf = document.querySelector("[name=csrfmiddlewaretoken]").value;
  const errorBox = document.querySelector("[data-pay-error]");
  const holdLeft = document.querySelector("[data-hold-left]");
  const holdBox = document.querySelector("[data-hold]");

  const showError = (text) => {
    errorBox.textContent = text;
    errorBox.hidden = false;
    errorBox.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const post = (url, body) => fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: { "X-CSRFToken": csrf, "Content-Type": "application/json", "X-Requested-With": "fetch" },
    body: JSON.stringify(body || {}),
  });

  // The seat hold countdown
  let expiresAt = data.holdExpiresAt ? new Date(data.holdExpiresAt) : null;
  const tick = () => {
    if (!expiresAt || !holdLeft) return;
    const seconds = Math.max(0, Math.round((expiresAt - Date.now()) / 1000));
    holdLeft.textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
    holdBox.classList.toggle("is-low", seconds < 120);
    holdBox.classList.toggle("is-over", seconds === 0);
  };
  tick();
  setInterval(tick, 1000);

  const start = () => {
    if (!window.Moyasar) {
      showError(gettext("The payment form could not be loaded. Check your connection and reload the page."));
      return;
    }
    window.Moyasar.init({
      ...data.config,
      element: ".mysr-form",
      on_initiating: async () => {
        try {
          const response = await post(data.prepareUrl);
          const answer = await response.json();
          if (!response.ok || !answer.ok) {
            showError(answer.error || gettext("This booking can't be paid right now."));
            if (answer.redirect) setTimeout(() => { window.location.href = answer.redirect; }, 2500);
            return false;                       // stop: Moyasar does not create the payment
          }
          if (answer.holdExpiresAt) { expiresAt = new Date(answer.holdExpiresAt); tick(); }
          errorBox.hidden = true;
          return true;
        } catch (error) {
          showError(gettext("Connection problem. Please check your internet and try again."));
          return false;
        }
      },
      on_completed: async (payment) => {
        // Keep the payment id on the server before 3-D Secure. If this fails, the callback and the webhook still
        // bring the id, so the customer is never blocked here.
        try { await post(data.saveUrl, { id: payment.id }); } catch (error) { /* ignore */ }
      },
      on_failure: (error) => {
        showError(typeof error === "string" ? error : gettext("The payment could not be started. Please try again."));
      },
    });
  };

  if (document.readyState === "complete") start();
  else window.addEventListener("load", start);
})();
