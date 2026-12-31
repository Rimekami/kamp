(function () {
  const box = document.getElementById("incogStatus");

  function checkIncog() {
    return new Promise((resolve) => {
      try {
        if (typeof browser !== "undefined" && browser.extension && browser.extension.isAllowedIncognitoAccess) {
          browser.extension.isAllowedIncognitoAccess().then(resolve).catch(() => resolve(false));
        } else if (typeof chrome !== "undefined" && chrome.extension && chrome.extension.isAllowedIncognitoAccess) {
          chrome.extension.isAllowedIncognitoAccess((ok) => resolve(Boolean(ok)));
        } else {
          resolve(false);
        }
      } catch (_e) {
        resolve(false);
      }
    });
  }

  async function check() {
    const ok = await checkIncog();
    if (ok) {
      box.className = "status-box ready";
      box.textContent = "✓ HARİKA! Gizli Pencere / InPrivate izni AKTİF. Kurulum tamamlandı!";
    } else {
      box.className = "status-box missing";
      box.textContent = "⚠ DİKKAT: Gizli Pencere / InPrivate izni şu an KAPALI! Lütfen tarayıcınıza uygun adımı uygulayın.";
    }
  }

  check();
  setInterval(check, 1500);
})();
