/**
 * Chromium tabanlı tarayıcılar (Chrome, Edge, Brave, Opera, Vivaldi) için
 * Manifest V3 Service Worker giriş noktası.
 * Firefox ise manifest.json içindeki background.scripts dizisini doğrudan yükler.
 */
importScripts("blacklist.js", "background.js");
