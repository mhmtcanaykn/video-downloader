const statusBadge = document.getElementById("statusBadge");
const platformTag = document.getElementById("platformTag");
const pageUrlEl = document.getElementById("pageUrl");
const formatSelect = document.getElementById("formatSelect");
const qualitySelect = document.getElementById("qualitySelect");
const downloadPageBtn = document.getElementById("downloadPageBtn");
const feedbackEl = document.getElementById("feedback");
const streamCountEl = document.getElementById("streamCount");
const streamListEl = document.getElementById("streamList");
const floatingToggle = document.getElementById("floatingToggle");

let activeTabUrl = "";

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

function sendDownload(url, referer = activeTabUrl) {
  setFeedback("Masaüstü uygulamaya gönderiliyor...");
  chrome.runtime.sendMessage(
    {
      type: "SEND_DOWNLOAD",
      payload: {
        url,
        media_type: formatSelect.value,
        quality: qualitySelect.value,
        auto_start: true,
        referer: referer && referer.startsWith("http") ? referer : "",
      },
    },
    (res) => {
      if (chrome.runtime.lastError || !res?.ok) {
        setFeedback(res?.error || "Bağlantı kurulamadı.", "error");
      } else {
        setFeedback("İndirme masaüstü uygulamaya aktarıldı ✓", "success");
      }
    }
  );
}

formatSelect.addEventListener("change", () => {
  qualitySelect.disabled = formatSelect.value === "mp3";
  chrome.storage.local.set({ preferredMediaType: formatSelect.value });
});

qualitySelect.addEventListener("change", () => {
  chrome.storage.local.set({ preferredQuality: qualitySelect.value });
});

downloadPageBtn.addEventListener("click", () => {
  if (!activeTabUrl.startsWith("http")) {
    setFeedback("Bu sekmede geçerli bir web adresi yok.", "error");
    return;
  }
  sendDownload(activeTabUrl);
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
    },
    (data) => {
      floatingToggle.checked = Boolean(data.showFloatingButton);
      if (data.preferredMediaType === "mp3" || data.preferredMediaType === "mp4") {
        formatSelect.value = data.preferredMediaType;
      }
      if (
        ["En İyi", "2160p", "1440p", "1080p", "720p", "480p", "360p"].includes(
          data.preferredQuality
        )
      ) {
        qualitySelect.value = data.preferredQuality;
      }
      qualitySelect.disabled = formatSelect.value === "mp3";
    }
  );

  chrome.runtime.sendMessage({ type: "CHECK_HEALTH" }, (res) => {
    if (res?.online) {
      statusBadge.textContent = "Masaüstü Bağlı";
      statusBadge.className = "badge online";
    } else {
      statusBadge.textContent = "Masaüstü Kapalı";
      statusBadge.className = "badge offline";
    }
  });

  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab) return;

  activeTabUrl = tab.url || "";
  pageUrlEl.textContent = activeTabUrl || "URL alınamadı";
  platformTag.textContent = detectPlatform(activeTabUrl);

  chrome.runtime.sendMessage(
    { type: "GET_TAB_STREAMS", tabId: tab.id },
    (res) => {
      const streams = res?.streams || [];
      streamCountEl.textContent = String(streams.length);
      if (!streams.length) return;

      streamListEl.innerHTML = "";
      for (const item of streams) {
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
        btn.textContent = "İndir";
        btn.addEventListener("click", () =>
          sendDownload(item.url, item.referer || activeTabUrl)
        );

        row.appendChild(meta);
        row.appendChild(btn);
        streamListEl.appendChild(row);
      }
    }
  );
}

init();
