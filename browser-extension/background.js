const BRIDGE_BASE = "http://127.0.0.1:47892";
const MAX_STREAMS_PER_TAB = 12;
const STREAM_KEY_PREFIX = "tabStreams:";
const MAX_FALLBACK_STREAMS = 8;
const tabWriteChains = new Map();
// requestId -> { referer, origin } as the browser really sent them.
const pendingRequestHeaders = new Map();
const MAX_PENDING_REQUESTS = 500;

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

  let path = lowerUrl;
  try {
    path = new URL(url).pathname.toLowerCase();
  } catch {
    // Keep the full URL
  }

  if (path.endsWith(".m3u8") || lowerUrl.includes(".m3u8?") || lowerType.includes("mpegurl")) {
    return "HLS (.m3u8)";
  }
  if (path.endsWith(".mpd") || lowerUrl.includes(".mpd?") || lowerType.includes("dash+xml")) {
    return "DASH (.mpd)";
  }
  if (/\.isml?\/manifest/.test(path) || lowerType.includes("vnd.ms-sstr+xml")) {
    return "Smooth Streaming (.ism)";
  }
  if (path.endsWith(".f4m") || lowerType.includes("f4m")) {
    return "HDS (.f4m)";
  }
  // MPEG-TS parts are segments of an HLS stream, never a whole video.
  if (lowerType.includes("mp2t")) {
    return null;
  }
  if (path.endsWith(".mp4") || path.endsWith(".m4v") || lowerType.includes("video/mp4")) {
    return "MP4";
  }
  if (path.endsWith(".webm") || lowerType.includes("video/webm")) {
    return "WebM";
  }
  if (path.endsWith(".mkv") || lowerType.includes("matroska")) {
    return "MKV";
  }
  if (path.endsWith(".mov") || lowerType.includes("quicktime")) {
    return "MOV";
  }
  if (lowerType.startsWith("video/")) {
    return "Video";
  }
  return null;
}

function isManifestLabel(label) {
  return /HLS|DASH|Smooth|HDS/.test(label || "");
}

function rememberRequestHeaders(details) {
  const headers = details.requestHeaders || [];
  const find = (name) => {
    const h = headers.find((x) => x.name.toLowerCase() === name);
    return h ? h.value || "" : "";
  };
  if (pendingRequestHeaders.size >= MAX_PENDING_REQUESTS) {
    const oldest = pendingRequestHeaders.keys().next().value;
    pendingRequestHeaders.delete(oldest);
  }
  pendingRequestHeaders.set(details.requestId, {
    referer: find("referer"),
    origin: find("origin"),
  });
}

const sendHeadersFilter = {
  urls: ["http://*/*", "https://*/*"],
  types: ["media", "xmlhttprequest", "other"],
};
try {
  // Chrome hides Referer/Origin unless "extraHeaders" is requested.
  chrome.webRequest.onSendHeaders.addListener(rememberRequestHeaders, sendHeadersFilter, [
    "requestHeaders",
    "extraHeaders",
  ]);
} catch {
  chrome.webRequest.onSendHeaders.addListener(rememberRequestHeaders, sendHeadersFilter, [
    "requestHeaders",
  ]);
}

for (const event of [chrome.webRequest.onCompleted, chrome.webRequest.onErrorOccurred]) {
  event.addListener((details) => pendingRequestHeaders.delete(details.requestId), {
    urls: ["http://*/*", "https://*/*"],
  });
}

function recordStream(tabId, url, label, referer = "", origin = "") {
  if (tabId < 0 || !url.startsWith("http")) return;
  if (isSegmentChunk(url)) return;

  enqueueTabWrite(tabId, async () => {
    const list = await getTabStreams(tabId);
    if (list.some((item) => item.url === url)) return;

    list.unshift({ url, label, referer, origin, timestamp: Date.now() });
    if (list.length > MAX_STREAMS_PER_TAB) {
      list.pop();
    }
    await setTabStreams(tabId, list);

    chrome.action.setBadgeText({ tabId, text: String(list.length) }).catch(() => {});
    chrome.action.setBadgeBackgroundColor({ tabId, color: "#2563eb" }).catch(() => {});
    // Let the top frame show its button even when the player sits in an iframe.
    chrome.tabs.sendMessage(tabId, { type: "STREAMS_UPDATED" }, { frameId: 0 }).catch(() => {});
  });
}

chrome.webRequest.onHeadersReceived.addListener(
  (details) => {
    if (details.tabId < 0) return;
    const headers = details.responseHeaders || [];
    const ctHeader = headers.find((h) => h.name.toLowerCase() === "content-type");
    const contentType = ctHeader ? ctHeader.value || "" : "";

    const sent = pendingRequestHeaders.get(details.requestId) || {};
    pendingRequestHeaders.delete(details.requestId);

    const label = classifyMediaUrl(details.url, contentType);
    if (label) {
      const referer = sent.referer || details.documentUrl || details.initiator || "";
      const origin = sent.origin || details.initiator || "";
      recordStream(details.tabId, details.url, label, referer, origin);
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

async function fallbackStreamsFor(tabId, excludeUrl) {
  const streams = await getTabStreams(tabId);
  // Manifests first: a lone MP4 on a movie page is often an ad or a preview.
  const ordered = [
    ...streams.filter((s) => isManifestLabel(s.label)),
    ...streams.filter((s) => !isManifestLabel(s.label)),
  ];
  return ordered
    .filter((s) => s.url !== excludeUrl)
    .slice(0, MAX_FALLBACK_STREAMS)
    .map((s) => ({ url: s.url, referer: s.referer || "" }));
}

async function sendToDesktopApp(payload, tabId) {
  const enriched = {
    ...payload,
    user_agent: payload?.user_agent || navigator.userAgent || "",
  };
  if (tabId !== undefined && tabId !== null && tabId >= 0 && !enriched.fallback_streams) {
    enriched.fallback_streams = await fallbackStreamsFor(tabId, enriched.url);
  }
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
    const tabId = message.tabId ?? sender.tab?.id;
    sendToDesktopApp(message.payload, tabId).then(sendResponse);
    return true;
  }

  if (message.type === "GET_TAB_STREAMS") {
    const tabId = message.tabId ?? sender.tab?.id;
    getTabStreams(tabId).then((streams) => sendResponse({ streams }));
    return true;
  }

  return false;
});
