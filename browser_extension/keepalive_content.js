/**
 * Chromium Service Worker ve Firefox MV3 Event Page'in sekme açıkken askıya alınmasını önleyen keepalive portu.
 */
(function () {
  const extApi = typeof browser !== "undefined" ? browser : chrome;
  let port = null;

  function connectKeepAlive() {
    try {
      port = extApi.runtime.connect({ name: "kamp_keepalive" });
      port.onDisconnect.addListener(() => {
        port = null;
        setTimeout(connectKeepAlive, 3000);
      });
    } catch (_e) {}
  }

  connectKeepAlive();
  setInterval(() => {
    if (port) {
      try {
        port.postMessage({ type: "ping" });
      } catch (_e) {
        connectKeepAlive();
      }
    } else {
      connectKeepAlive();
    }
  }, 10000);
})();
