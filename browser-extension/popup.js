const appTitleEl = document.getElementById("appTitle");
const langToggle = document.getElementById("langToggle");
const statusBadge = document.getElementById("statusBadge");
const activePageLabel = document.getElementById("activePageLabel");
const platformTag = document.getElementById("platformTag");
const pageUrlEl = document.getElementById("pageUrl");
const formatSelect = document.getElementById("formatSelect");
const qualitySelect = document.getElementById("qualitySelect");
const optMp4 = document.getElementById("optMp4");
const optMp3 = document.getElementById("optMp3");
const optWav = document.getElementById("optWav");
const optBest = document.getElementById("optBest");
const downloadPageBtn = document.getElementById("downloadPageBtn");
const feedbackEl = document.getElementById("feedback");
const streamsLabel = document.getElementById("streamsLabel");
const streamCountEl = document.getElementById("streamCount");
const streamListEl = document.getElementById("streamList");
const floatingToggle = document.getElementById("floatingToggle");
const floatingLabel = document.getElementById("floatingLabel");

const I18N = {
  tr: {
    appTitle: "Video İndirici",
    checking: "Kontrol ediliyor...",
    online: "Masaüstü Bağlı",
    offline: "Masaüstü Kapalı",
    activePage: "Aktif Sayfa",
    noUrl: "URL alınamadı",
    fmtMp4: "MP4 (Video)",
    fmtMp3: "MP3 (Ses)",
    fmtWav: "WAV (Edit)",
    qualityBest: "En İyi",
    downloadPage: "Bu Sayfadaki Videoyu İndir",
    streamsTitle: "Yakalanan Medya Akışları",
    streamsEmpty: "Henüz doğrudan akış yakalanmadı.",
    streamDownload: "İndir",
    floatingText: "Video sayfalarında ⬇ İndir butonunu göster",
    sending: "Masaüstü uygulamaya gönderiliyor...",
    connError: "Bağlantı kurulamadı.",
    sentOk: "İndirme masaüstü uygulamaya aktarıldı ✓",
    invalidTabUrl: "Bu sekmede geçerli bir web adresi yok.",
  },
  en: {
    appTitle: "Video Downloader",
    checking: "Checking...",
    online: "Desktop Online",
    offline: "Desktop Offline",
    activePage: "Active Page",
    noUrl: "URL unavailable",
    fmtMp4: "MP4 (Video)",
    fmtMp3: "MP3 (Audio)",
    fmtWav: "WAV (Edit)",
    qualityBest: "Best",
    downloadPage: "Download Video on This Page",
    streamsTitle: "Captured Media Streams",
    streamsEmpty: "No direct streams captured yet.",
    streamDownload: "Download",
    floatingText: "Show ⬇ Download button on video pages",
    sending: "Sending to desktop app...",
    connError: "Could not connect to desktop app.",
    sentOk: "Sent to desktop app ✓",
    invalidTabUrl: "No valid web URL in this tab.",
  },
};

let currentLang = "tr";
let isDesktopOnline = null;
let activeTabUrl = "";
let activeTabId = null;
let activeTabTitle = "";
let capturedStreams = [];

function t(key) {
  return (I18N[currentLang] && I18N[currentLang][key]) || I18N.tr[key] || key;
}

function applyLanguage() {
  document.documentElement.lang = currentLang;
  document.title = t("appTitle");
  appTitleEl.textContent = t("appTitle");
  langToggle.textContent = currentLang.toUpperCase();
  activePageLabel.textContent = t("activePage");
  optMp4.textContent = t("fmtMp4");
  optMp3.textContent = t("fmtMp3");
  optWav.textContent = t("fmtWav");
  optBest.textContent = t("qualityBest");
  downloadPageBtn.textContent = t("downloadPage");
  streamsLabel.textContent = t("streamsTitle");
  floatingLabel.textContent = t("floatingText");
  if (!activeTabUrl) {
    pageUrlEl.textContent = t("noUrl");
  }
  updateStatusBadge();
  renderStreams();
}

function updateStatusBadge() {
  if (isDesktopOnline === true) {
    statusBadge.textContent = t("online");
    statusBadge.className = "badge online";
  } else if (isDesktopOnline === false) {
    statusBadge.textContent = t("offline");
    statusBadge.className = "badge offline";
  } else {
    statusBadge.textContent = t("checking");
    statusBadge.className = "badge offline";
  }
}

function detectPlatform(url) {
  try {
    const parsed = new URL(url);
    const host = parsed.hostname.toLowerCase();
    const path = parsed.pathname.toLowerCase();
    if (host.includes("youtube.com") || host.includes("youtu.be")) {
      return path.includes("/shorts/") ? "YouTube Shorts" : "YouTube";
    }
    if (host.includes("tiktok.com")) return "TikTok";
    if (host.includes("instagram.com")) return "Instagram";
    return host;
  } catch {
    return "—";
  }
}

function setFeedback(text, kind = "") {
  feedbackEl.textContent = text;
  feedbackEl.className = `feedback ${kind}`.trim();
}

function sendDownload(url, referer = activeTabUrl, origin = "", withStreams = false) {
  setFeedback(t("sending"));
  chrome.runtime.sendMessage(
    {
      type: "SEND_DOWNLOAD",
      // A page download carries the tab's captured streams as fallbacks.
      tabId: withStreams ? activeTabId : null,
      payload: {
        url,
        media_type: formatSelect.value,
        quality: qualitySelect.value,
        auto_start: true,
        referer: referer && referer.startsWith("http") ? referer : "",
        origin: origin && origin.startsWith("http") ? origin : "",
        page_title: activeTabTitle,
      },
    },
    (res) => {
      if (chrome.runtime.lastError || !res?.ok) {
        setFeedback(res?.error || t("connError"), "error");
      } else {
        setFeedback(t("sentOk"), "success");
      }
    }
  );
}

function renderStreams() {
  streamCountEl.textContent = String(capturedStreams.length);
  streamListEl.innerHTML = "";
  if (!capturedStreams.length) {
    const empty = document.createElement("div");
    empty.className = "empty";
    empty.textContent = t("streamsEmpty");
    streamListEl.appendChild(empty);
    return;
  }

  for (const item of capturedStreams) {
    const row = document.createElement("div");
    row.className = "stream-item";

    const meta = document.createElement("div");
    meta.className = "stream-meta";

    const tag = document.createElement("div");
    tag.className = "stream-tag";
    tag.textContent = item.label;

    const urlText = document.createElement("div");
    urlText.className = "stream-url";
    urlText.textContent = item.url;
    urlText.title = item.url;

    meta.appendChild(tag);
    meta.appendChild(urlText);

    const btn = document.createElement("button");
    btn.className = "mini-btn";
    btn.textContent = t("streamDownload");
    btn.addEventListener("click", () =>
      sendDownload(item.url, item.referer || activeTabUrl, item.origin || "")
    );

    row.appendChild(meta);
    row.appendChild(btn);
    streamListEl.appendChild(row);
  }
}

langToggle.addEventListener("click", () => {
  currentLang = currentLang === "tr" ? "en" : "tr";
  chrome.storage.local.set({ preferredLanguage: currentLang });
  applyLanguage();
});

formatSelect.addEventListener("change", () => {
  qualitySelect.disabled = formatSelect.value !== "mp4";
  chrome.storage.local.set({ preferredMediaType: formatSelect.value });
});

qualitySelect.addEventListener("change", () => {
  chrome.storage.local.set({ preferredQuality: qualitySelect.value });
});

downloadPageBtn.addEventListener("click", () => {
  if (!activeTabUrl.startsWith("http")) {
    setFeedback(t("invalidTabUrl"), "error");
    return;
  }
  sendDownload(activeTabUrl, activeTabUrl, "", true);
});

floatingToggle.addEventListener("change", () => {
  chrome.storage.local.set({ showFloatingButton: floatingToggle.checked });
});

async function init() {
  chrome.storage.local.get(
    {
      showFloatingButton: true,
      preferredMediaType: "mp4",
      preferredQuality: "En İyi",
      preferredLanguage: "tr",
    },
    (data) => {
      currentLang = data.preferredLanguage === "en" ? "en" : "tr";
      floatingToggle.checked = Boolean(data.showFloatingButton);
      if (["mp4", "mp3", "wav"].includes(data.preferredMediaType)) {
        formatSelect.value = data.preferredMediaType;
      }
      if (
        ["En İyi", "2160p", "1440p", "1080p", "720p", "480p", "360p"].includes(
          data.preferredQuality
        )
      ) {
        qualitySelect.value = data.preferredQuality;
      }
      qualitySelect.disabled = formatSelect.value !== "mp4";
      applyLanguage();
    }
  );

  chrome.runtime.sendMessage({ type: "CHECK_HEALTH" }, (res) => {
    isDesktopOnline = Boolean(res?.online);
    updateStatusBadge();
  });

  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab) return;

  activeTabUrl = tab.url || "";
  activeTabId = tab.id ?? null;
  activeTabTitle = tab.title || "";
  pageUrlEl.textContent = activeTabUrl || t("noUrl");
  platformTag.textContent = detectPlatform(activeTabUrl);

  chrome.runtime.sendMessage(
    { type: "GET_TAB_STREAMS", tabId: tab.id },
    (res) => {
      capturedStreams = res?.streams || [];
      renderStreams();
    }
  );
}

init();
