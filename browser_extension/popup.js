(function () {
  const extApi = typeof browser !== "undefined" ? browser : chrome;

  function fmt(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = sec % 60;
    return h > 0
      ? `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
      : `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function getBrowserSettingsHint() {
    const baseUrl = extApi.runtime.getURL("");
    if (baseUrl.startsWith("moz-extension://")) {
      return "<code>about:addons</code> → Eklentiye tıklayın → <strong>'Gizli pencerelerde çalışmasına izin ver'</strong> → İzin ver";
    }
    const ua = navigator.userAgent || "";
    if (ua.includes("Edg/")) {
      return "<code>edge://extensions</code> → Detaylar → <strong>'InPrivate modunda izin ver'</strong> anahtarını açın";
    }
    if (ua.includes("OPR/")) {
      return "<code>opera://extensions</code> → Detaylar → <strong>'Gizli modda izin ver'</strong> anahtarını açın";
    }
    return "<code>chrome://extensions</code> (veya <code>brave://extensions</code>) → Detaylar → <strong>'Gizli modda izin ver'</strong> anahtarını açın";
  }

  function checkIncog() {
    return new Promise((resolve) => {
      try {
        if (typeof browser !== "undefined" && browser.extension && browser.extension.isAllowedIncognitoAccess) {
          browser.extension.isAllowedIncognitoAccess().then(resolve).catch(() => resolve(false));
        } else if (chrome.extension && chrome.extension.isAllowedIncognitoAccess) {
          chrome.extension.isAllowedIncognitoAccess((ok) => resolve(Boolean(ok)));
        } else {
          resolve(false);
        }
      } catch (_e) {
        resolve(false);
      }
    });
  }

  async function render() {
    const incog = await checkIncog();
    const incogBox = document.getElementById("incognitoBox");
    if (incog) {
      incogBox.className = "ok";
      incogBox.textContent = "✓ Gizli Pencere / InPrivate koruma izni AKTİF.";
    } else {
      incogBox.className = "warn";
      incogBox.innerHTML = `<strong>ZORUNLU AYAR EKSİK:</strong><br>${getBrowserSettingsHint()}`;
    }

    extApi.storage.local.get(["campStatus"], (stored) => {
      const st = (stored && stored.campStatus) || {};
      const mode = st.mode || "PRE_CAMP";
      document.getElementById("campTitle").textContent = (st.camp_name || "KAMP ODAK").toUpperCase();
      const badge = document.getElementById("modeBadge");
      badge.textContent = mode;
      badge.style.background =
        mode === "STUDY" || mode === "CAMP_FINISHED"
          ? "#2E8B57"
          : mode === "BREAK"
          ? "#D48806"
          : "#252830";

      document.getElementById("timerText").textContent = fmt(st.remaining_seconds || 0);
      document.getElementById("subjectText").textContent = `Seçili Ders: ${st.selected_subject || "—"}`;
      document.getElementById("apiText").textContent = st.api_online
        ? "Masaüstü API (localhost:8765): BAĞLI (2 sn Heartbeat)"
        : "Masaüstü API (localhost:8765): Bekleniyor";
    });
  }

  document.getElementById("guideBtn").addEventListener("click", () => {
    extApi.tabs.create({ url: extApi.runtime.getURL("onboarding.html") });
  });

  render();
  setInterval(render, 1000);
})();
