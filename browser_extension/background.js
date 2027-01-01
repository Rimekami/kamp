/**
 * Kamp — Çapraz Tarayıcı (Chrome, Edge, Brave, Opera, Vivaldi, Firefox) MV3 Arka Plan Servisi
 * - Her 2 saniyede bir localhost:8765/status adresinden durumu alır ve tarayıcı kimliğiyle heartbeat iletir.
 * - Hem Chromium Service Worker hem de Firefox Event Page mimarisinde uykuya geçmeden kesintisiz çalışır.
 */

const extApi = typeof browser !== "undefined" ? browser : chrome;
const API_BASE = "http://127.0.0.1:8765";

let currentStatus = {
  camp_name: "Sınav Haftası",
  mode: "PRE_CAMP",
  selected_subject: "Ders",
  remaining_seconds: 0,
  block_end_epoch_ms: 0,
  camp_end_epoch_ms: 0,
  api_online: false,
  camp_finished: false
};

let detectedBrowserSlug = "chromium";
let pollTimer = null;
const recentlyReportedUrls = new Map();
const keepAlivePorts = new Set();

async function detectBrowserFamily() {
  try {
    const baseUrl = extApi.runtime.getURL("");
    if (baseUrl.startsWith("moz-extension://")) {
      detectedBrowserSlug = "firefox";
      return detectedBrowserSlug;
    }
    const ua = (self.navigator && self.navigator.userAgent) || "";
    if (ua.includes("Edg/")) {
      detectedBrowserSlug = "edge";
    } else if (ua.includes("OPR/") || ua.includes("Opera")) {
      detectedBrowserSlug = "opera";
    } else if (ua.includes("Vivaldi/")) {
      detectedBrowserSlug = "vivaldi";
    } else if (self.navigator && self.navigator.brave && typeof self.navigator.brave.isBrave === "function") {
      const isB = await self.navigator.brave.isBrave();
      detectedBrowserSlug = isB ? "brave" : "chrome";
    } else {
      detectedBrowserSlug = "chrome";
    }
  } catch (_e) {
    detectedBrowserSlug = "chrome";
  }
  return detectedBrowserSlug;
}

// 1) İçerik betiği Port bağlantısı (hem Chromium Service Worker hem Firefox Event Page'i canlı tutar)
extApi.runtime.onConnect.addListener((port) => {
  if (port.name === "kamp_keepalive") {
    keepAlivePorts.add(port);
    port.onMessage.addListener(() => {
      if (!pollTimer) startPollingLoop();
    });
    port.onDisconnect.addListener(() => {
      keepAlivePorts.delete(port);
    });
  }
});

// 2) webRequest tamamlanma dinleyicisi (Firefox MV3 boşta kalma sayacını sıfırlar)
if (extApi.webRequest && extApi.webRequest.onCompleted) {
  try {
    extApi.webRequest.onCompleted.addListener(
      () => {},
      { urls: ["http://127.0.0.1:8765/*"] }
    );
  } catch (_e) {}
}

// 3) Yedek dakikalık alarm (Service Worker herhangi bir nedenle uyursa uyandırır)
extApi.alarms.create("kamp_pulse", { periodInMinutes: 0.5 });
extApi.alarms.onAlarm.addListener(() => {
  if (!pollTimer) startPollingLoop();
  pollDesktopStatus();
});

extApi.runtime.onInstalled.addListener(async (details) => {
  await detectBrowserFamily();
  const stored = await storageGet(["onboardingShown"]);
  if (details.reason === "install" && !stored.onboardingShown) {
    await storageSet({ onboardingShown: true });
    extApi.tabs.create({ url: extApi.runtime.getURL("onboarding.html") });
  }
  startPollingLoop();
});

extApi.runtime.onStartup.addListener(async () => {
  await detectBrowserFamily();
  startPollingLoop();
});

function storageGet(keys) {
  return new Promise((resolve) => {
    try {
      const res = extApi.storage.local.get(keys, (items) => {
        resolve(items || {});
      });
      if (res && typeof res.then === "function") {
        res.then((items) => resolve(items || {})).catch(() => resolve({}));
      }
    } catch (_e) {
      resolve({});
    }
  });
}

function storageSet(obj) {
  return new Promise((resolve) => {
    try {
      const res = extApi.storage.local.set(obj, () => resolve());
      if (res && typeof res.then === "function") {
        res.then(() => resolve()).catch(() => resolve());
      }
    } catch (_e) {
      resolve();
    }
  });
}

function checkIncognitoAllowed() {
  return new Promise((resolve) => {
    try {
      if (typeof browser !== "undefined" && browser.extension && browser.extension.isAllowedIncognitoAccess) {
        browser.extension.isAllowedIncognitoAccess().then(resolve).catch(() => resolve(false));
      } else if (typeof chrome !== "undefined" && chrome.extension && chrome.extension.isAllowedIncognitoAccess) {
        chrome.extension.isAllowedIncognitoAccess((allowed) => resolve(Boolean(allowed)));
      } else {
        resolve(false);
      }
    } catch (_e) {
      resolve(false);
    }
  });
}

function touchChromiumKeepAliveApi() {
  // Chromium 110+ MV3'te herhangi bir chrome.* API çağrısı Service Worker 30sn sayacını uzatır
  try {
    if (extApi.runtime && extApi.runtime.getPlatformInfo) {
      extApi.runtime.getPlatformInfo(() => {});
    }
  } catch (_e) {}
}

async function pollDesktopStatus() {
  touchChromiumKeepAliveApi();
  const incognitoAllowed = await checkIncognitoAllowed();
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 1600);

  try {
    const resp = await fetch(
      `${API_BASE}/status?source=extension&browser=${encodeURIComponent(detectedBrowserSlug)}&incognito=${incognitoAllowed}`,
      {
        method: "GET",
        cache: "no-store",
        signal: controller.signal
      }
    );
    clearTimeout(timeoutId);

    if (resp.ok) {
      const data = await resp.json();
      const prevMode = currentStatus.mode;
      currentStatus = {
        ...data,
        block_end_epoch_ms: data.mode === "STUDY" ? (data.block_end_epoch_ms || 0) : 0,
        api_online: true,
        browser_slug: detectedBrowserSlug,
        incognito_allowed: incognitoAllowed,
        camp_finished: data.mode === "CAMP_FINISHED"
      };

      await storageSet({ campStatus: currentStatus });
      updateBadge(currentStatus.mode, true);

      if (currentStatus.mode === "STUDY" && prevMode !== "STUDY") {
        await scanAllOpenTabs();
      }
    }
  } catch (_err) {
    clearTimeout(timeoutId);
    const now = Date.now();
    if (currentStatus.camp_end_epoch_ms > 0 && now >= currentStatus.camp_end_epoch_ms) {
      currentStatus.mode = "CAMP_FINISHED";
      currentStatus.camp_finished = true;
    } else if (
      currentStatus.mode === "STUDY" &&
      currentStatus.block_end_epoch_ms > 0 &&
      now >= currentStatus.block_end_epoch_ms
    ) {
      currentStatus.mode = "FREE";
    }
    currentStatus.api_online = false;
    await storageSet({ campStatus: currentStatus });
    updateBadge(currentStatus.mode, false);
  }
}

function updateBadge(mode, online = true) {
  if (!extApi.action || !extApi.action.setBadgeText) return;
  try {
    if (mode === "STUDY") {
      extApi.action.setBadgeText({ text: "ODAK" });
      extApi.action.setBadgeBackgroundColor({ color: "#2E8B57" });
    } else if (mode === "BREAK") {
      extApi.action.setBadgeText({ text: "MOLA" });
      extApi.action.setBadgeBackgroundColor({ color: "#D48806" });
    } else if (mode === "CAMP_FINISHED") {
      extApi.action.setBadgeText({ text: "OK" });
      extApi.action.setBadgeBackgroundColor({ color: "#2E8B57" });
    } else if (!online) {
      extApi.action.setBadgeText({ text: "OFF" });
      extApi.action.setBadgeBackgroundColor({ color: "#8B90A0" });
    } else {
      extApi.action.setBadgeText({ text: "" });
    }
  } catch (_e) {}
}

async function reportViolationToDesktop(url, reason, category) {
  const now = Date.now();
  const key = `${category}:${url}`;
  if (now - (recentlyReportedUrls.get(key) || 0) < 5000) return;
  recentlyReportedUrls.set(key, now);

  try {
    await fetch(`${API_BASE}/violation`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source: `BROWSER_${detectedBrowserSlug.toUpperCase()}`,
        category: category || "BLACKLIST_SITE",
        detail: `Tarayıcı engeli (${detectedBrowserSlug}): ${reason}`,
        url: url
      })
    });
  } catch (_e) {}
}

async function enforceTabUrl(tabId, url) {
  if (currentStatus.camp_finished || currentStatus.mode !== "STUDY") return;
  if (!url || url.startsWith(extApi.runtime.getURL(""))) return;

  const verdict = self.KampBlacklist.evaluateUrlForStudyMode(url);
  if (!verdict.blocked) return;

  await reportViolationToDesktop(url, verdict.reason, verdict.category);

  const blockedPageUrl =
    extApi.runtime.getURL("blocked.html") +
    `?url=${encodeURIComponent(url)}` +
    `&reason=${encodeURIComponent(verdict.reason)}` +
    `&subject=${encodeURIComponent(currentStatus.selected_subject || "Ders")}` +
    `&camp=${encodeURIComponent(currentStatus.camp_name || "Sınav Haftası")}`;

  try {
    await extApi.tabs.update(tabId, { url: blockedPageUrl });
  } catch (_e) {
    try {
      await extApi.tabs.remove(tabId);
    } catch (_e2) {}
  }
}

async function scanAllOpenTabs() {
  if (currentStatus.mode !== "STUDY" || currentStatus.camp_finished) return;
  try {
    const tabs = await extApi.tabs.query({});
    for (const tab of tabs || []) {
      if (tab.id && tab.url) {
        await enforceTabUrl(tab.id, tab.url);
      }
    }
  } catch (_e) {}
}

extApi.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  const checkUrl = changeInfo.url || (tab && tab.url);
  if (checkUrl && currentStatus.mode === "STUDY") {
    enforceTabUrl(tabId, checkUrl);
  }
});

if (extApi.webNavigation && extApi.webNavigation.onBeforeNavigate) {
  extApi.webNavigation.onBeforeNavigate.addListener((details) => {
    if (details.frameId === 0 && details.url && currentStatus.mode === "STUDY") {
      enforceTabUrl(details.tabId, details.url);
    }
  });
}

if (extApi.webNavigation && extApi.webNavigation.onHistoryStateUpdated) {
  extApi.webNavigation.onHistoryStateUpdated.addListener((details) => {
    if (details.frameId === 0 && details.url && currentStatus.mode === "STUDY") {
      enforceTabUrl(details.tabId, details.url);
    }
  });
}

extApi.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || !msg.type) return false;
  if (msg.type === "GET_CAMP_STATUS") {
    sendResponse(currentStatus);
    return false;
  }
  if (msg.type === "YOUTUBE_SHORTS_DETECTED" && sender.tab && sender.tab.id) {
    if (currentStatus.mode === "STUDY" && !currentStatus.camp_finished) {
      enforceTabUrl(sender.tab.id, msg.url || sender.tab.url);
    }
    sendResponse({ ok: true });
    return false;
  }
  return false;
});

function startPollingLoop() {
  if (pollTimer) clearInterval(pollTimer);
  pollDesktopStatus();
  pollTimer = setInterval(pollDesktopStatus, 2000);
}

(async function bootstrap() {
  await detectBrowserFamily();
  const stored = await storageGet(["campStatus"]);
  if (stored.campStatus) {
    currentStatus = { ...currentStatus, ...stored.campStatus };
  }
  startPollingLoop();
})();
