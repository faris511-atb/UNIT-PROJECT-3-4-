/*
 * ClassicCinema - the seat map (step 2).
 * The seats are normal checkboxes in a form (the page works without JavaScript too);
 * this script updates the price summary and keeps the limit of seats.
 */
// Texts: gettext() / interpolate() from Django's JavaScript catalog (/jsi18n/, loaded in base.html)
const data = JSON.parse(document.getElementById("hall-data").textContent);
const form = document.getElementById("seat-form");
const boxes = [...form.querySelectorAll('input[name="seat"]')];
const byLabel = new Map(boxes.map((b) => [b.value, b]));
const sold = new Set(data.layout.sold);
const typeNames = data.layout.typeNames;
const continueBtn = form.querySelector("[data-continue]");
const linesBox = form.querySelector("[data-summary-lines]");
const totalBox = form.querySelector("[data-summary-total]");


const selectedSeats = () => boxes.filter((b) => b.checked).map((b) => b.value);
const order = (a, b) => (a[0] === b[0] ? parseInt(a.slice(1), 10) - parseInt(b.slice(1), 10) : a.localeCompare(b));

// ------------------------------------------------------------------ the price summary
function updateSummary() {
  const seats = selectedSeats().sort(order);
  const lines = new Map();
  let total = 0;
  seats.forEach((label) => {
    const box = byLabel.get(label);
    const type = box.dataset.type;
    const price = parseInt(box.dataset.price, 10);
    const line = lines.get(type) || { name: typeNames[type], seats: [], total: 0 };
    line.seats.push(label);
    line.total += price;
    lines.set(type, line);
    total += price;
  });
  linesBox.innerHTML = seats.length
    ? [...lines.values()].map((l) => `<div class="summary-line"><div><b>${l.seats.length} &times; ${l.name}</b><small>${l.seats.join(", ")}</small></div><span>${interpolate(gettext("%(price)s SAR"), { price: l.total }, true)}</span></div>`).join("")
    : `<p class="muted summary-empty">${gettext("No seats chosen yet.")}</p>`;
  totalBox.textContent = interpolate(gettext("%(price)s SAR"), { price: total }, true);
  continueBtn.disabled = seats.length === 0;
}

boxes.forEach((box) => {
  box.addEventListener("change", () => {
    if (box.checked && selectedSeats().length > data.maxSeats) {
      box.checked = false;
      toast(interpolate(gettext("You can book up to %(max)s seats at a time."), { max: data.maxSeats }, true));
      return;
    }
    updateSummary();
  });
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
  el._t = setTimeout(() => el.classList.remove("show"), 2600);
}


updateSummary();
