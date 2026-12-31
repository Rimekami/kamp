(function () {
  const extApi = typeof browser !== "undefined" ? browser : chrome;
  const STYLE_ID = "kamp-youtube-focus-css";
  let activeMode = "PRE_CAMP";

  function applyMode(mode) {
    activeMode = mode || "PRE_CAMP";
    if (activeMode === "STUDY") {
      checkIfShortsAndBlock();
      injectCleanCss();
    } else {
      removeCleanCss();
    }
  }

  function checkIfShortsAndBlock() {
    if (activeMode !== "STUDY") return;
    if (window.location.pathname.toLowerCase().startsWith("/shorts")) {
      try {
        extApi.runtime.sendMessage({
          type: "YOUTUBE_SHORTS_DETECTED",
          url: window.location.href
        });
      } catch (_e) {}
    }
  }

  function injectCleanCss() {
    if (document.getElementById(STYLE_ID)) return;
    const link = document.createElement("link");
    link.id = STYLE_ID;
    link.rel = "stylesheet";
    link.type = "text/css";
    link.href = extApi.runtime.getURL("youtube_clean.css");
    (document.head || document.documentElement).appendChild(link);
  }

  function removeCleanCss() {
    const el = document.getElementById(STYLE_ID);
    if (el) el.remove();
  }

  try {
    extApi.storage.local.get(["campStatus"], (res) => {
      if (res && res.campStatus && res.campStatus.mode) {
        applyMode(res.campStatus.mode);
      }
    });
  } catch (_e) {}

  extApi.storage.onChanged.addListener((changes, area) => {
    if (area === "local" && changes.campStatus && changes.campStatus.newValue) {
      applyMode(changes.campStatus.newValue.mode);
    }
  });

  window.addEventListener("yt-navigate-start", checkIfShortsAndBlock, true);
  window.addEventListener("yt-navigate-finish", checkIfShortsAndBlock, true);
  window.addEventListener("popstate", checkIfShortsAndBlock, true);
})();
