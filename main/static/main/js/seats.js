/*
 * ClassicCinema - the seat map (step 2) and the 3D view of the hall.
 * The seats are normal checkboxes in a form (the page works without JavaScript too);
 * this script updates the price summary, keeps the limit of seats, and opens the 3D hall.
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
const label3d = document.querySelectorAll("[data-3d-label]");

let hall = null;          // the 3D hall (made the first time it opens)
let lastPicked = null;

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
  const last = seats[seats.length - 1];
  label3d.forEach((el) => { el.textContent = last ? interpolate(gettext("See the view from %(seat)s in 3D"), { seat: last }, true) : gettext("See your view in 3D"); });
  if (hall) hall.setSelected(seats);
  refreshMiniMap();
  refreshSeatCard();
}

boxes.forEach((box) => {
  box.addEventListener("change", () => {
    if (box.checked && selectedSeats().length > data.maxSeats) {
      box.checked = false;
      toast(interpolate(gettext("You can book up to %(max)s seats at a time."), { max: data.maxSeats }, true));
      return;
    }
    if (box.checked) lastPicked = box.value;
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

// ------------------------------------------------------------------ the 3D view
const overlay = document.getElementById("hall3d");
const host = overlay.querySelector("[data-host]");
const loading = overlay.querySelector("[data-loading]");
const card = overlay.querySelector("[data-seat-card]");
const playBtn = overlay.querySelector("[data-play]");
const muteBtn = overlay.querySelector("[data-mute]");
const overviewBtn = overlay.querySelector("[data-overview]");
const backBtn = overlay.querySelector("[data-back-seat]");
const miniRows = overlay.querySelector("[data-mini-rows]");
const toggleBtn = overlay.querySelector("[data-seat-toggle]");
let sitting = null;       // the seat the camera is in
let playing = false;

function buildMiniMap() {
  // a small copy of the seat map, to jump to any seat
  const { rows, blocks } = data.layout;
  miniRows.innerHTML = rows.map((row) => {
    let n = 0;
    const groups = blocks.map((size) => {
      let dots = "";
      for (let k = 0; k < size; k++) {
        n += 1;
        dots += `<button type="button" class="mini-seat" data-mini="${row}${n}" title="${row}${n}"></button>`;
      }
      return `<span class="mini-block">${dots}</span>`;
    }).join("");
    return `<div class="mini-row"><span class="mini-label">${row}</span>${groups}</div>`;
  }).join("");
  miniRows.addEventListener("click", (ev) => {
    const dot = ev.target.closest("[data-mini]");
    if (dot) sitIn(dot.dataset.mini);
  });
}

function refreshMiniMap() {
  const chosen = new Set(selectedSeats());
  miniRows.querySelectorAll("[data-mini]").forEach((dot) => {
    const l = dot.dataset.mini;
    dot.className = "mini-seat" + (sold.has(l) ? " is-sold" : "") + (chosen.has(l) ? " is-selected" : "") + (l === sitting ? " is-here" : "");
  });
}

function refreshSeatCard() {
  if (!hall || !sitting) { card.hidden = true; return; }
  const info = hall.seatInfo(sitting);
  card.hidden = false;
  card.querySelector("[data-seat-label]").textContent = interpolate(gettext("Seat %(seat)s"), { seat: info.label }, true);
  card.querySelector("[data-seat-type]").textContent = `${typeNames[info.type]} · ${interpolate(gettext("%(price)s SAR"), { price: info.price }, true)}`;
  card.querySelector("[data-seat-verdict]").textContent = gettext(info.verdict);
  card.querySelector("[data-seat-distance]").textContent = interpolate(gettext("%(meters)s m"), { meters: info.distance }, true);
  card.querySelector("[data-seat-angle]").textContent = `${info.fillAngle}°`;
  card.querySelector("[data-seat-height]").textContent = info.height ? interpolate(gettext("%(meters)s m up"), { meters: info.height }, true) : gettext("Floor level");
  const chosen = selectedSeats().includes(info.label);
  const text = toggleBtn.querySelector("[data-seat-toggle-text]");
  const icon = toggleBtn.querySelector(".btn-icon i");
  toggleBtn.disabled = info.sold;
  toggleBtn.classList.toggle("is-chosen", chosen);
  text.textContent = info.sold ? gettext("This seat is taken") : chosen ? gettext("Chosen · tap to remove") : gettext("Choose this seat");
  icon.className = info.sold ? "bi bi-x-lg" : chosen ? "bi bi-check-lg" : "bi bi-plus-lg";
}

function sitIn(label, instant = false) {
  sitting = label;
  backBtn.hidden = true;
  hall.sitAt(label, { instant });
  refreshMiniMap();
  refreshSeatCard();
}

toggleBtn.addEventListener("click", () => {
  const box = byLabel.get(sitting);
  if (!box || box.disabled) return;
  box.checked = !box.checked;
  box.dispatchEvent(new Event("change"));
});

async function open3d() {
  overlay.hidden = false;
  document.body.classList.add("no-scroll");
  if (!hall) {
    const { CinemaHall } = await import("./hall3d.js?v=10");
    buildMiniMap();
    hall = new CinemaHall(host, { ...data, selected: selectedSeats() }, {
      onPick: (label) => {
        if (label === sitting) {                       // clicking your own seat chooses it
          toggleBtn.click();
          return;
        }
        sitIn(label);
      },
      onTrailerEnd: () => setPlaying(false),
      onMuted: (muted) => showMuted(muted),
      onLights: (off) => overlay.classList.toggle("lights-off", off),
    });
    hall.resize();
    hall.start();
    window.movieHall = hall;          // handy to look at in the browser console
    loading.hidden = true;
    // a short cinematic start: the whole hall, then fly to the seat
    const first = lastPicked || selectedSeats().slice(-1)[0] || hall.bestSeat();
    setTimeout(() => sitIn(first), 700);
  } else {
    hall.start();
    hall.resize();
    const chosen = selectedSeats();
    if (lastPicked && lastPicked !== sitting) sitIn(lastPicked);
    else if (!sitting && chosen.length) sitIn(chosen[chosen.length - 1]);
  }
  hall.setSelected(selectedSeats());
  refreshMiniMap();
  refreshSeatCard();
}

function close3d() {
  overlay.hidden = true;
  document.body.classList.remove("no-scroll");
  if (hall) {
    hall.stopTrailer();
    hall.stop();
  }
  setPlaying(false);
}

function setPlaying(on) {
  playing = on;
  playBtn.innerHTML = on ? `<i class="bi bi-pause-fill"></i> <span>${gettext("Pause")}</span>` : `<i class="bi bi-play-fill"></i> <span>${gettext("Play trailer")}</span>`;
  playBtn.classList.toggle("is-on", on);
  muteBtn.hidden = !hasTrailer || !(on || hall?.iframe || hall?.video);
}

function showMuted(muted) {
  muteBtn.innerHTML = muted ? `<i class="bi bi-volume-mute-fill"></i> <span>${gettext("Sound off")}</span>` : `<i class="bi bi-volume-up-fill"></i> <span>${gettext("Sound on")}</span>`;
}

const hasTrailer = Boolean(data.movie.trailerFile || data.movie.youtubeId);

playBtn.addEventListener("click", () => {
  if (!hall) return;
  if (playing) hall.pauseTrailer(); else hall.playTrailer();
  setPlaying(!playing);
  if (!hasTrailer && playing) toast(gettext("This movie has no trailer yet: showing its pictures on the screen."));
});

muteBtn.addEventListener("click", () => hall.setMuted(!hall.muted));

overviewBtn.addEventListener("click", () => {
  hall.overview();
  backBtn.hidden = !sitting;
  card.hidden = true;
});
backBtn.addEventListener("click", () => sitIn(sitting));

document.querySelectorAll("[data-open-3d]").forEach((el) => el.addEventListener("click", (ev) => { ev.preventDefault(); open3d(); }));
overlay.querySelector("[data-close-3d]").addEventListener("click", close3d);

// keyboard: Esc closes, arrows move between seats (left / right in the row, up = a row back, down = a row forward)
document.addEventListener("keydown", (ev) => {
  if (overlay.hidden || !hall) return;
  if (ev.key === "Escape") { close3d(); return; }
  if (!sitting || !["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(ev.key)) return;
  ev.preventDefault();
  const rows = data.layout.rows;
  const perRow = data.layout.blocks.reduce((a, b) => a + b, 0);
  let r = rows.indexOf(sitting[0]);
  let n = parseInt(sitting.slice(1), 10);
  if (ev.key === "ArrowLeft") n = Math.max(1, n - 1);
  if (ev.key === "ArrowRight") n = Math.min(perRow, n + 1);
  if (ev.key === "ArrowUp") r = Math.min(rows.length - 1, r + 1);
  if (ev.key === "ArrowDown") r = Math.max(0, r - 1);
  const next = `${rows[r]}${n}`;
  if (next !== sitting) sitIn(next);
});

updateSummary();
