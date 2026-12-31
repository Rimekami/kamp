/**
 * Kamp — Gömülü Kapsamlı Kara Liste & Eğitim Beyaz Listesi
 * Tüm tarayıcılarla (Chrome, Edge, Brave, Opera, Vivaldi, Firefox) uyumludur.
 */

const ALWAYS_ALLOWED_DOMAINS = [
  "gemini.google.com",
  "web.whatsapp.com",
  "localhost",
  "127.0.0.1",
  // Akademik, Üniversite & Eğitim Kaynakları
  "scholar.google.com",
  "scholar.google.com.tr",
  "dergipark.org.tr",
  "tez.yok.gov.tr",
  "yok.gov.tr",
  "tubitak.gov.tr",
  "arxiv.org",
  "wolframalpha.com",
  "desmos.com",
  "geogebra.org",
  "symbolab.com",
  "mathway.com",
  "overleaf.com",
  "khanacademy.org",
  "ocw.mit.edu",
  "coursera.org",
  "edx.org",
  "udemy.com",
  "wikipedia.org",
  "wikimedia.org",
  "stackoverflow.com",
  "stackexchange.com",
  "superuser.com",
  "github.com",
  "gitlab.com",
  "docs.python.org",
  "developer.mozilla.org",
  "cppreference.com",
  "geeksforgeeks.org",
  "ieee.org",
  "acm.org",
  "sciencedirect.com",
  "springer.com",
  "researchgate.net",
  "jstor.org",
  "drive.google.com",
  "docs.google.com",
  "notebooklm.google.com",
  "accounts.google.com"
];

const BLACKLISTED_DOMAINS = [
  // Sosyal Medya & Sohbet
  "instagram.com", "twitter.com", "x.com", "tiktok.com", "facebook.com", "fb.com",
  "threads.net", "snapchat.com", "pinterest.com", "pin.it", "tumblr.com", "linkedin.com",
  "bsky.app", "vk.com", "ok.ru", "weibo.com", "discord.com", "discord.gg",
  "discordapp.com", "telegram.org", "t.me", "bereal.com",

  // Video, Dizi, Film, Canlı Yayın & Eğlence
  "netflix.com", "twitch.tv", "kick.com", "primevideo.com", "disneyplus.com",
  "max.com", "hbomax.com", "hulu.com", "peacocktv.com", "appletv.apple.com",
  "blutv.com", "exxen.com", "gain.tv", "tabii.com", "puhutv.com", "mubi.com",
  "todtv.com.tr", "digiturkplay.com.tr", "tvplus.com.tr", "ssportplus.com",
  "crunchyroll.com", "myanimelist.net", "anilist.co", "dailymotion.com",
  "vimeo.com", "9gag.com", "imgur.com", "giphy.com", "tenor.com",
  "imdb.com", "letterboxd.com", "rottentomatoes.com", "sinemalar.com", "beyazperde.com",

  // Forum, Sözlük & Topluluk
  "reddit.com", "redd.it", "eksisozluk.com", "eksisozluk1999.com", "eksisozluk111.com",
  "eksiseyler.com", "uludagsozluk.com", "incisozluk.com.tr", "normalsozluk.com",
  "donanimhaber.com", "technopat.net", "shiftdelete.net", "webtekno.com",
  "tamindir.com", "kizlarsoruyor.com", "r10.net", "wmaraci.com", "4chan.org",
  "4channel.org", "8kun.top",

  // Haber, Spor, Bahis & Magazin
  "hurriyet.com.tr", "milliyet.com.tr", "sabah.com.tr", "sozcu.com.tr",
  "haberturk.com", "ntv.com.tr", "cnnturk.com", "cumhuriyet.com.tr",
  "birgun.net", "t24.com.tr", "duvar.com.tr", "gazeteduvar.com.tr",
  "ensonhaber.com", "haberler.com", "sondakika.com", "mynet.com",
  "onedio.com", "listelist.com", "mackolik.com", "sahadan.com",
  "fanatik.com.tr", "fotomac.com.tr", "sporx.com", "ajansspor.com",
  "trtspor.com.tr", "beinsports.com.tr", "transfermarkt.com.tr", "transfermarkt.com",
  "flashscore.com.tr", "flashscore.com", "sofascore.com", "nesine.com",
  "bilyoner.com", "misli.com", "iddaa.com", "tuttur.com", "oley.com",

  // Oyun & Oyun Platformları
  "steampowered.com", "steamcommunity.com", "epicgames.com", "riotgames.com",
  "leagueoflegends.com", "playvalorant.com", "op.gg", "u.gg", "blitz.gg",
  "tracker.gg", "faceit.com", "hltv.org", "vlr.gg", "roblox.com", "minecraft.net",
  "ea.com", "ubisoft.com", "battle.net", "blizzard.com", "gog.com", "itch.io",
  "humblebundle.com", "xbox.com", "playstation.com", "nintendo.com", "ign.com",
  "gamespot.com", "pcgamer.com", "kotaku.com", "polygon.com", "eurogamer.net",
  "oyungezer.com.tr", "merlininkazani.com", "chess.com", "lichess.org",
  "poki.com", "crazygames.com", "krunker.io", "agar.io", "slither.io",
  "geoguessr.com", "wordle.com",

  // Alışveriş & İlan
  "trendyol.com", "hepsiburada.com", "amazon.com.tr", "amazon.com", "n11.com",
  "ciceksepeti.com", "pazarama.com", "pttavm.com", "idefix.com", "kitapyurdu.com",
  "dr.com.tr", "sahibinden.com", "letgo.com", "dolap.com", "gardrops.com",
  "temu.com", "aliexpress.com", "shein.com", "ebay.com", "etsy.com", "zara.com",
  "bershka.com", "pullandbear.com", "mango.com", "boyner.com.tr", "lcw.com",
  "defacto.com.tr", "nike.com", "adidas.com.tr", "mediamarkt.com.tr",
  "vatanbilgisayar.com", "teknosa.com", "itopya.com", "incehesap.com",
  "sinerji.gen.tr", "akakce.com", "cimri.com", "epey.com",
  "yemeksepeti.com", "getir.com", "migros.com.tr"
];

const BLOCKED_URL_KEYWORDS = [
  "pornhub", "xvideos", "xnxx", "xhamster", "redtube", "youporn",
  "spankbang", "eporner", "tube8", "tnaflix", "hqporner", "beeg",
  "chaturbate", "stripchat", "bongacams", "livejasmin", "cam4",
  "onlyfans", "fansly", "manyvids", "rule34", "nhentai", "hanime",
  "e-hentai", "gelbooru", "danbooru", "redgifs", "erome", "fapello",
  "porn", "xxx", "nsfw", "hentai", "sexvideo", "adultvideo", "camgirl",
  "escort", "eskort", "ifsahaber", "ifsa",
  "hdfilmcehennemi", "fullhdfilmizlesene", "jetfilmizle", "filmmodu",
  "dizipal", "dizibox", "dizigom", "dizilla", "diziyou", "yabancidizi",
  "diziwatch", "turkanime", "tranimeizle", "diziizle", "filmizle",
  "canlimacizle", "selcuksports", "taraftarium", "justintv",
  "sweetbonanza", "gatesofolympus", "casinoslot", "denemebonusu",
  "kacakbahis", "betturkey", "holiganbet", "marsbahis", "jojobet"
];

const INTERNAL_SAFE_PROTOCOLS = new Set([
  "moz-extension:",
  "chrome-extension:",
  "extension:",
  "about:",
  "chrome:",
  "edge:",
  "brave:",
  "opera:",
  "vivaldi:",
  "devtools:",
  "file:",
  "blob:",
  "data:"
]);

function hostMatchesDomain(hostname, domain) {
  return hostname === domain || hostname.endsWith("." + domain);
}

function evaluateUrlForStudyMode(rawUrl) {
  if (!rawUrl) return { blocked: false, reason: "", category: "" };

  let parsed;
  try {
    parsed = new URL(rawUrl);
  } catch (_e) {
    return { blocked: false, reason: "", category: "" };
  }

  const protocol = parsed.protocol.toLowerCase();
  if (INTERNAL_SAFE_PROTOCOLS.has(protocol)) {
    return { blocked: false, reason: "", category: "" };
  }

  const host = parsed.hostname.toLowerCase().replace(/^www\./, "");
  const fullPath = (parsed.pathname + parsed.search).toLowerCase();
  const fullLower = rawUrl.toLowerCase();

  if (
    parsed.pathname.toLowerCase().endsWith(".pdf") ||
    host.endsWith(".edu.tr") ||
    host.endsWith(".edu") ||
    host.endsWith(".ac.uk")
  ) {
    return { blocked: false, reason: "", category: "" };
  }

  for (const allowed of ALWAYS_ALLOWED_DOMAINS) {
    if (hostMatchesDomain(host, allowed)) {
      return { blocked: false, reason: "", category: "" };
    }
  }

  if (hostMatchesDomain(host, "youtube.com") || hostMatchesDomain(host, "youtu.be")) {
    if (
      parsed.pathname.toLowerCase().startsWith("/shorts") ||
      parsed.pathname.toLowerCase().includes("/shorts/")
    ) {
      return {
        blocked: true,
        reason: "YouTube Shorts (STUDY modunda yalnızca konu anlatımı videoları serbesttir)",
        category: "YOUTUBE_SHORTS"
      };
    }
    return { blocked: false, reason: "", category: "" };
  }

  for (const blockedDomain of BLACKLISTED_DOMAINS) {
    if (hostMatchesDomain(host, blockedDomain)) {
      return {
        blocked: true,
        reason: `Kara Liste Sitesi: ${blockedDomain}`,
        category: "BLACKLIST_SITE"
      };
    }
  }

  if (host.includes("eksisozluk") || host.includes("dizipal") || host.includes("dizibox")) {
    return {
      blocked: true,
      reason: `Kara Liste Alan Adı: ${host}`,
      category: "BLACKLIST_SITE"
    };
  }

  const scanTarget = host + fullPath;
  for (const kw of BLOCKED_URL_KEYWORDS) {
    if (kw.length <= 4) {
      const re = new RegExp(`(^|[^a-z0-9])${kw}([^a-z0-9]|$)`, "i");
      if (re.test(scanTarget)) {
        return {
          blocked: true,
          reason: `Uygunsuz URL Anahtar Kelimesi Engeli (${kw})`,
          category: "BLOCKED_KEYWORD"
        };
      }
    } else if (fullLower.includes(kw)) {
      return {
        blocked: true,
        reason: `Yasaklı İçerik / Anahtar Kelime Engeli (${kw})`,
        category: "BLOCKED_KEYWORD"
      };
    }
  }

  return { blocked: false, reason: "", category: "" };
}

self.KampBlacklist = {
  evaluateUrlForStudyMode,
  ALWAYS_ALLOWED_DOMAINS,
  BLACKLISTED_DOMAINS
};
