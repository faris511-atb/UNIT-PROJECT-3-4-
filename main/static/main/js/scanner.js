/* The door staff's ticket scanner.
// Texts: gettext() / interpolate() from Django's JavaScript catalog (/jsi18n/, loaded in base.html)
   The camera is read a few times a second; every QR code found is sent to the server (bookings:ticket_scan), which
   checks its signature, the payment, whether it was used, and the entry time, and admits it if all is fine.
   Uses the browser's BarcodeDetector when there is one (Chrome on Android), otherwise jsQR (iPhone, Firefox).
   The camera only works on https:// pages or on http://localhost / 127.0.0.1. */
(() => {
  const root = document.querySelector("[data-scanner]");
  if (!root) return;
  const scanUrl = root.dataset.scanUrl;
  const csrf = document.querySelector("[name=csrfmiddlewaretoken]").value;
  const video = root.querySelector("[data-video]");
  const canvas = root.querySelector("[data-canvas]");
  const context = canvas.getContext("2d", { willReadFrequently: true });
  const startBox = root.querySelector("[data-start]");
  const startButton = root.querySelector("[data-start-button]");
  const cameraError = root.querySelector("[data-camera-error]");
  const result = root.querySelector("[data-result]");
  const resultIcon = root.querySelector("[data-result-icon]");
  const resultTitle = root.querySelector("[data-result-title]");
  const resultText = root.querySelector("[data-result-text]");
  const resultMeta = root.querySelector("[data-result-meta]");
  const countOk = root.querySelector("[data-count-ok]");
  const countBad = root.querySelector("[data-count-bad]");
  const soundBox = root.querySelector("[data-sound]");

  const ICONS = { admitted: "bi-check-circle-fill", busy: "bi-hourglass-split", idle: "bi-upc-scan" };
  let detector = null;
  let busy = false;
  let lastCode = "";
  let lastTime = 0;
  let ignoreFor = 6000;                      // ms: how long the same QR is ignored (longer after it was admitted)
  let audio = null;

  const show = (kind, title, text, meta) => {
    result.className = `scan-result is-${kind}`;
    resultIcon.className = `bi ${ICONS[kind] || "bi-x-octagon-fill"}`;
    resultTitle.textContent = title;
    resultText.textContent = text || "";
    resultMeta.textContent = meta || "";
  };

  const beep = (good) => {
    if (navigator.vibrate) navigator.vibrate(good ? 120 : [80, 60, 80, 60, 200]);
    if (!soundBox.checked) return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      const notes = good ? [880, 1320] : [220, 180];
      notes.forEach((frequency, i) => {
        const osc = audio.createOscillator();
        const gain = audio.createGain();
        osc.frequency.value = frequency;
        osc.type = good ? "sine" : "square";
        gain.gain.value = 0.15;
        osc.connect(gain).connect(audio.destination);
        const at = audio.currentTime + i * 0.13;
        osc.start(at);
        osc.stop(at + 0.12);
      });
    } catch (error) { /* no sound */ }
  };

  const check = async (code) => {
    busy = true;
    show("busy", "Checking…", "");
    try {
      const response = await fetch(scanUrl, {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": csrf, "Content-Type": "application/json" },
        body: JSON.stringify({ code }),
      });
      if (response.status === 403) throw new Error(gettext("You are not allowed to check tickets (log in again)."));
      if (!response.ok) throw new Error(interpolate(gettext("The server answered %(status)s."), { status: response.status }, true));
      const answer = await response.json();
      const meta = answer.seat ? `${interpolate(gettext("Seat %(seat)s"), { seat: answer.seat }, true)} · ${answer.movie} · ${answer.starts} · ${answer.hall}` : "";
      show(answer.ok ? "admitted" : "refused", answer.ok ? interpolate(gettext("Admitted · Seat %(seat)s"), { seat: answer.seat }, true) : answer.title,
        answer.ok ? "" : answer.text, meta);
      beep(answer.ok);
      ignoreFor = answer.ok ? 30000 : 6000;  // don't turn a just-admitted ticket red while it is still being held up
      const counter = answer.ok ? countOk : countBad;
      counter.textContent = Number(counter.textContent) + 1;
      setTimeout(() => { busy = false; }, answer.ok ? 1500 : 2500);
    } catch (error) {
      show("refused", gettext("Could not check"), error.message || gettext("Check the connection and try again."));
      beep(false);
      lastCode = "";                       // allow the same code again after a network problem
      setTimeout(() => { busy = false; }, 2000);
    }
  };

  const found = (code) => {
    const now = Date.now();
    if (!code || busy) return;
    if (code === lastCode && now - lastTime < ignoreFor) return;   // the same ticket still in front of the camera
    lastCode = code;
    lastTime = now;
    check(code);
  };

  const readFrame = async () => {
    if (video.readyState >= video.HAVE_ENOUGH_DATA && !busy) {
      try {
        if (detector) {
          const codes = await detector.detect(video);
          if (codes.length) found(codes[0].rawValue);
        } else if (window.jsQR) {
          const width = Math.min(video.videoWidth, 720);
          const height = Math.round(video.videoHeight * (width / video.videoWidth));
          canvas.width = width;
          canvas.height = height;
          context.drawImage(video, 0, 0, width, height);
          const code = window.jsQR(context.getImageData(0, 0, width, height).data, width, height,
            { inversionAttempts: "dontInvert" });
          if (code) found(code.data);
        }
      } catch (error) { /* a bad frame: try the next one */ }
    }
    setTimeout(() => requestAnimationFrame(readFrame), 120);
  };

  const start = async () => {
    cameraError.hidden = true;
    if (!window.isSecureContext || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      cameraError.textContent = gettext("The camera only works on an https:// address (or on this computer at 127.0.0.1). "
        + "Open the site through its https address, or use “Type a ticket code”.");
      cameraError.hidden = false;
      return;
    }
    try {
      if ("BarcodeDetector" in window) {
        const formats = await window.BarcodeDetector.getSupportedFormats();
        if (formats.includes("qr_code")) detector = new window.BarcodeDetector({ formats: ["qr_code"] });
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
      video.srcObject = stream;
      await video.play();
      startBox.hidden = true;
      show("idle", gettext("Ready"), gettext("Waiting for a QR code…"));
      readFrame();
    } catch (error) {
      cameraError.textContent = error && error.name === "NotAllowedError"
        ? gettext("Camera access was refused. Allow the camera for this site in the browser settings, then press Start.")
        : gettext("No camera could be opened on this device.");
      cameraError.hidden = false;
    }
  };

  startButton.addEventListener("click", start);
})();
