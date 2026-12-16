// The trailer on the Movie Details page (movies/movie_detail.html).
// The page loads only the cover picture; the video loads when the play button is pressed:
// - data-video: a video file on the cloud storage (Cloudflare R2), played with the browser's own player
// - data-youtube: a YouTube link (Edit Movie), played with YouTube's player

(function () {
  const start = document.querySelector(".trailer-start");
  if (!start) return;

  if (start.dataset.youtube) {
    // The HD cover (maxresdefault) is missing for some old videos: YouTube then sends a small grey picture,
    // so use the standard cover, and the movie's own picture if YouTube can't be reached at all.
    const cover = start.querySelector("img");
    const fallback = () => {
      if (!cover.dataset.standard) {
        cover.dataset.standard = "1";
        cover.src = `https://i.ytimg.com/vi/${start.dataset.youtube}/hqdefault.jpg`;
      } else if (!cover.dataset.movie) {
        cover.dataset.movie = "1";
        cover.src = start.dataset.cover;
      }
    };
    cover.addEventListener("error", fallback);
    cover.addEventListener("load", () => { if (!cover.dataset.standard && cover.naturalWidth < 200) fallback(); });
    if (cover.complete && cover.naturalWidth && cover.naturalWidth < 200) fallback();
  }

  let player = null;

  function play() {
    if (player) {                                            // already open: just play the file again
      if (player.tagName === "VIDEO") player.play().catch(() => {});
      return;
    }
    if (start.dataset.video) {
      player = document.createElement("video");
      player.src = start.dataset.video;
      player.controls = true;
      player.playsInline = true;
      player.preload = "auto";
      player.poster = start.dataset.cover;
      player.setAttribute("aria-label", start.dataset.title);
      start.replaceWith(player);
      player.play().catch(() => {});                          // the browser may wait for one more tap
      return;
    }
    const params = new URLSearchParams({
      autoplay: "1", rel: "0", modestbranding: "1", playsinline: "1", iv_load_policy: "3",
      hl: document.documentElement.lang || "en",               // the player's buttons in the site's language
    });
    player = document.createElement("iframe");
    // youtube-nocookie: YouTube does not set tracking cookies until the visitor plays the video
    player.src = `https://www.youtube-nocookie.com/embed/${start.dataset.youtube}?${params}`;
    player.title = start.dataset.title;
    player.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
    player.allowFullscreen = true;
    player.referrerPolicy = "strict-origin-when-cross-origin";
    start.replaceWith(player);
  }

  start.addEventListener("click", play);

  // "Watch Trailer" at the top of the page: go down to the trailer and play it
  document.querySelectorAll("[data-play-trailer]").forEach((link) => {
    link.addEventListener("click", (event) => {
      event.preventDefault();
      document.getElementById("trailer").scrollIntoView({ behavior: "smooth", block: "center" });
      history.replaceState(null, "", "#trailer");
      play();
    });
  });
})();
