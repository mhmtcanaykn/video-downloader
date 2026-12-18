const BRIDGE_BASE = "http://127.0.0.1:47892";
const MAX_STREAMS_PER_TAB = 12;
const STREAM_KEY_PREFIX = "tabStreams:";
const tabWriteChains = new Map();

function enqueueTabWrite(tabId, fn) {
  const prev = tabWriteChains.get(tabId) || Promise.resolve();
  const next = prev.then(fn, fn).finally(() => {
    if (tabWriteChains.get(tabId) === next) {
      tabWriteChains.delete(tabId);
    }
  });
  tabWriteChains.set(tabId, next);
  return next;
}

function streamKey(tabId) {
  return `${STREAM_KEY_PREFIX}${tabId}`;
}

async function getTabStreams(tabId) {
  if (tabId === undefined || tabId === null || tabId < 0) return [];
  const key = streamKey(tabId);
  try {
    const data = await chrome.storage.session.get({ [key]: [] });
    return Array.isArray(data[key]) ? data[key] : [];
  } catch {
    return [];
  }
}

async function setTabStreams(tabId, list) {
  const key = streamKey(tabId);
  try {
    await chrome.storage.session.set({ [key]: list });
  } catch {
    // Ignore storage quota/transient errors
  }
}

async function clearTabStreams(tabId) {
  const key = streamKey(tabId);
  try {
    await chrome.storage.session.remove(key);
  } catch {
    // Ignore
  }
}

function isSegmentChunk(url) {
  try {
    const parsed = new URL(url);
    const pathname = parsed.pathname.toLowerCase();
    if (pathname.endsWith(".ts") || pathname.endsWith(".m4s")) {
      return true;
    }
    if (parsed.searchParams.has("range") && !pathname.endsWith(".mp4")) {
      return true;
    }
  } catch {
    return false;
  }
  return false;
}

function classifyMediaUrl(url, contentType = "") {
  const lowerUrl = url.toLowerCase();
  const lowerType = contentType.toLowerCase();

  if (lowerUrl.includes(".m3u8") || lowerType.includes("mpegurl")) {
    return "HLS (.m3u8)";
  }
  if (lowerUrl.includes(".mpd") || lowerType.includes("dash+xml")) {
    return "DASH (.mpd)";
  }
  if (lowerUrl.includes(".mp4") || lowerType.includes("video/mp4")) {
    return "MP4";
  }
  if (lowerUrl.includes(".webm") || lowerType.includes("video/webm")) {
    return "WebM";
  }
  if (lowerType.startsWith("video/")) {
    return "Video";
  }
  return null;
}

function recordStream(tabId, url, label, referer = "") {
  if (tabId < 0 || !url.startsWith("http")) return;
  if (isSegmentChunk(url)) return;

  enqueueTabWrite(tabId, async () => {
    const list = await getTabStreams(tabId);
    if (list.some((item) => item.url === url)) return;

    list.unshift({ url, label, referer, timestamp: Date.now() });
    if (list.length > MAX_STREAMS_PER_TAB) {
      list.pop();
    }
    await setTabStreams(tabId, list);

    chrome.action.setBadgeText({ tabId, text: String(list.length) }).catch(() => {});
    chrome.action.setBadgeBackgroundColor({ tabId, color: "#2563eb" }).catch(() => {});
  });
}

chrome.webRequest.onHeadersReceived.addListener(
  (details) => {
    if (details.tabId < 0) return;
    const headers = details.responseHeaders || [];
    const ctHeader = headers.find((h) => h.name.toLowerCase() === "content-type");
    const contentType = ctHeader ? ctHeader.value || "" : "";

    const label = classifyMediaUrl(details.url, contentType);
    if (label) {
      const referer = details.documentUrl || details.initiator || "";
      recordStream(details.tabId, details.url, label, referer);
    }
  },
  { urls: ["http://*/*", "https://*/*"] },
  ["responseHeaders"]
);

chrome.tabs.onRemoved.addListener((tabId) => {
  clearTabStreams(tabId);
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (changeInfo.status === "loading") {
    clearTabStreams(tabId);
    chrome.action.setBadgeText({ tabId, text: "" }).catch(() => {});
  }
});

async function checkBridgeHealth() {
  try {
    const res = await fetch(`${BRIDGE_BASE}/health`, { method: "GET" });
    if (!res.ok) return { online: false };
    const data = await res.json();
    return { online: data.status === "ok", info: data };
  } catch {
    return { online: false };
  }
}

async function sendToDesktopApp(payload) {
  const enriched = {
    ...payload,
    user_agent: payload?.user_agent || navigator.userAgent || "",
  };
  try {
    const res = await fetch(`${BRIDGE_BASE}/download`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(enriched),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      return { ok: false, error: data.error || `HTTP ${res.status}` };
    }
    return { ok: true, data };
  } catch {
    return {
      ok: false,
      error: "Masaüstü uygulama kapalı. Önce Video İndirici'yi açın.",
    };
  }
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type === "CHECK_HEALTH") {
    checkBridgeHealth().then(sendResponse);
    return true;
  }

  if (message.type === "SEND_DOWNLOAD") {
    sendToDesktopApp(message.payload).then(sendResponse);
    return true;
  }

  if (message.type === "GET_TAB_STREAMS") {
    const tabId = message.tabId ?? sender.tab?.id;
    getTabStreams(tabId).then((streams) => sendResponse({ streams }));
    return true;
  }

  return false;
});
