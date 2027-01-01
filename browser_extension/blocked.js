(function () {
  const extApi = typeof browser !== "undefined" ? browser : chrome;
  const params = new URLSearchParams(window.location.search);
  const blockedUrl = params.get("url") || "";
  const reason = params.get("reason") || "Kara Liste Engeli";
  const initialSubject = params.get("subject") || "Ders";
  const campName = params.get("camp") || "Kamp";

  document.getElementById("campBadge").textContent = `${campName.toUpperCase()} • ODAK MODU AKTİF`;
  document.getElementById("reasonText").textContent = `Engel Nedeni: ${reason}`;
  document.getElementById("blockedUrlText").textContent = blockedUrl;
  document.getElementById("subjLabel").textContent = `Aktif Ders: ${initialSubject}`;

  function fmt(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function refresh() {
    try {
      extApi.storage.local.get(["campStatus"], (res) => {
        const st = res && res.campStatus;
        if (!st) return;
        if (st.mode && st.mode !== "STUDY") {
          if (blockedUrl && (blockedUrl.startsWith("http://") || blockedUrl.startsWith("https://"))) {
            window.location.replace(blockedUrl);
            return;
          }
        }
        document.getElementById("remTimer").textContent = fmt(st.remaining_seconds);
        if (st.selected_subject) {
          document.getElementById("subjLabel").textContent = `Aktif Ders: ${st.selected_subject}`;
        }
      });
    } catch (_e) {}
  }

  refresh();
  setInterval(refresh, 1000);
})();
