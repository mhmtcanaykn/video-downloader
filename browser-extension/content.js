(() => {
  const HOST_ID = "video-indirici-floating-host";
  let showButton = true;
  let preferredMediaType = "mp4";
  let preferredQuality = "En İyi";
  let buttonEl = null;
  let hostEl = null;
  let tabHasStreams = false;
  let targetEl = null;
  let targetObserver = null;
  let positionFrame = null;
  const MIN_PLAYER_WIDTH = 260;
  const MIN_PLAYER_HEIGHT = 160;
  const EDGE_GAP = 10;

  function isSupportedVideoPage() {
    const host = location.hostname.toLowerCase();
    const path = location.pathname.toLowerCase();

    if (host.includes("youtube.com")) {
      return path.startsWith("/watch") || path.startsWith("/shorts/");
    }
    if (host.includes("tiktok.com")) {
      return path.includes("/video/") || document.querySelector("video") !== null;
    }
    if (host.includes("instagram.com")) {
      return (
        path.startsWith("/reel/") ||
        path.startsWith("/reels/") ||
        path.startsWith("/p/") ||
        document.querySelector("video") !== null
      );
    }
    return false;
  }

  function isPlayerSized(el) {
    const rect = el.getBoundingClientRect();
    return rect.width >= MIN_PLAYER_WIDTH && rect.height >= MIN_PLAYER_HEIGHT;
  }

  // The largest player on the page: a <video>, or, once the extension has
  // captured a stream in this tab, an iframe (movie sites usually embed the
  // player in a cross-origin iframe, so the top page has no <video> of its own).
  function findTargetPlayer() {
    const candidates = [...document.querySelectorAll("video")];
    if (tabHasStreams) {
      candidates.push(...document.querySelectorAll("iframe"));
    }
    let best = null;
    let bestArea = 0;
    for (const el of candidates) {
      if (!isPlayerSized(el)) continue;
      const rect = el.getBoundingClientRect();
      const area = rect.width * rect.height;
      if (area > bestArea) {
        best = el;
        bestArea = area;
      }
    }
    return best;
  }

  function setTarget(el) {
    if (el === targetEl) return;
    if (targetObserver) targetObserver.disconnect();
    targetEl = el;
    if (el && typeof ResizeObserver === "function") {
      targetObserver = targetObserver || new ResizeObserver(schedulePosition);
      targetObserver.observe(el);
    }
  }

  // Pin the button to the player's top-right corner, like IDM. Without a
  // player (e.g. YouTube before the video loads) it falls back to the corner
  // of the window.
  function positionButton() {
    positionFrame = null;
    if (!hostEl) return;

    if (!targetEl || !targetEl.isConnected || !isPlayerSized(targetEl)) {
      setTarget(findTargetPlayer());
    }

    if (document.fullscreenElement) {
      // The fullscreen player covers everything; the button cannot sit above it.
      hostEl.style.display = "none";
      return;
    }

    if (!targetEl) {
      hostEl.style.display = "";
      hostEl.style.top = "auto";
      hostEl.style.left = "auto";
      hostEl.style.right = "18px";
      hostEl.style.bottom = "18px";
      return;
    }

    const rect = targetEl.getBoundingClientRect();
    const offscreen =
      rect.bottom < 40 || rect.top > window.innerHeight - 40 ||
      rect.right < 40 || rect.left > window.innerWidth - 40;
    if (offscreen) {
      hostEl.style.display = "none";
      return;
    }

    hostEl.style.display = "";
    const width = hostEl.offsetWidth || 130;
    const top = Math.max(EDGE_GAP, rect.top + EDGE_GAP);
    const left = Math.min(
      rect.right - width - EDGE_GAP,
      window.innerWidth - width - EDGE_GAP
    );
    hostEl.style.right = "auto";
    hostEl.style.bottom = "auto";
    hostEl.style.top = `${Math.round(top)}px`;
    hostEl.style.left = `${Math.round(Math.max(EDGE_GAP, left))}px`;
  }

  function schedulePosition() {
    if (positionFrame !== null) return;
    positionFrame = requestAnimationFrame(positionButton);
  }

  function refreshTabStreams() {
    chrome.runtime.sendMessage({ type: "GET_TAB_STREAMS" }, (res) => {
      if (chrome.runtime.lastError) return;
      tabHasStreams = Boolean(res?.streams?.length);
      ensureFloatingButton();
    });
  }

  function ensureFloatingButton() {
    if (!showButton) {
      removeFloatingButton();
      return;
    }

    setTarget(findTargetPlayer());
    const shouldShow = isSupportedVideoPage() || targetEl !== null;
    if (!shouldShow) {
      removeFloatingButton();
      return;
    }

    if (document.getElementById(HOST_ID)) {
      schedulePosition();
      return;
    }

    hostEl = document.createElement("div");
    hostEl.id = HOST_ID;
    hostEl.style.position = "fixed";
    hostEl.style.zIndex = "2147483647";

    const shadow = hostEl.attachShadow({ mode: "open" });
    shadow.innerHTML = `
      <style>
        button {
          display: flex;
          align-items: center;
          gap: 8px;
          padding: 10px 17px;
          border: 1px solid #ffffff40;
          border-radius: 999px;
          background: rgba(27, 25, 52, .9);
          backdrop-filter: blur(16px);
          color: #faf9ff;
          font: 600 14px "Segoe UI", sans-serif;
          cursor: pointer;
          box-shadow: 0 4px 16px #09062250;
          transition: background 150ms ease;
        }
        svg { color: #b7aaff; }
        button:disabled svg { display: none; }
        button:hover { background: #453b79; }
        button:focus-visible { outline: 3px solid #b7aaff; outline-offset: 2px; }
        button:disabled { cursor: default; }
      </style>
      <button type="button" title="Video İndirici uygulamasına gönder"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12m-5-5 5 5 5-5M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/></svg><span>İndir</span></button>
    `;

    buttonEl = shadow.querySelector("button");
    buttonEl.addEventListener("click", handleDownloadClick);
    document.documentElement.appendChild(hostEl);
    positionButton();
  }

  function removeFloatingButton() {
    const existing = document.getElementById(HOST_ID);
    if (existing) existing.remove();
    hostEl = null;
    buttonEl = null;
    setTarget(null);
  }

  function handleDownloadClick() {
    if (!buttonEl) return;
    buttonEl.disabled = true;
    buttonEl.querySelector("span").textContent = "Gönderiliyor...";

    chrome.runtime.sendMessage(
      {
        type: "SEND_DOWNLOAD",
        payload: {
          url: location.href,
          media_type: preferredMediaType,
          quality: preferredQuality,
          auto_start: true,
          referer: location.href,
          page_title: document.title || "",
        },
      },
      (response) => {
        if (!buttonEl) return;
        if (chrome.runtime.lastError || !response?.ok) {
          const errText = response?.error || "Uygulama kapalı";
          buttonEl.querySelector("span").textContent = errText.includes("kapalı")
            ? "Uygulama kapalı"
            : "Hata oluştu";
          buttonEl.title = errText;
          buttonEl.style.background = "#b91c1c";
        } else {
          buttonEl.querySelector("span").textContent = "Gönderildi ✓";
          buttonEl.title = "Video İndirici uygulamasına gönder";
          buttonEl.style.background = "#15803d";
        }

        setTimeout(() => {
          if (!buttonEl) return;
          buttonEl.disabled = false;
          buttonEl.title = "Video İndirici uygulamasına gönder";
          buttonEl.querySelector("span").textContent = "İndir";
          buttonEl.style.background = "";
        }, 2200);
      }
    );
  }

  chrome.storage.local.get(
    {
      showFloatingButton: true,
      preferredMediaType: "mp4",
      preferredQuality: "En İyi",
    },
    (data) => {
      showButton = Boolean(data.showFloatingButton);
      preferredMediaType = data.preferredMediaType || "mp4";
      preferredQuality = data.preferredQuality || "En İyi";
      ensureFloatingButton();
    }
  );

  chrome.runtime.onMessage.addListener((message) => {
    if (message?.type === "STREAMS_UPDATED") {
      refreshTabStreams();
    }
  });
  refreshTabStreams();

  chrome.storage.onChanged.addListener((changes) => {
    if (changes.showFloatingButton) {
      showButton = Boolean(changes.showFloatingButton.newValue);
      ensureFloatingButton();
    }
    if (changes.preferredMediaType) {
      preferredMediaType = changes.preferredMediaType.newValue || "mp4";
    }
    if (changes.preferredQuality) {
      preferredQuality = changes.preferredQuality.newValue || "En İyi";
    }
  });

  // Debounced observer + SPA navigation hooks (avoids periodic polling & layout reflows)
  let checkTimer = null;
  let lastUrl = location.href;

  function scheduleCheck(delay = 350) {
    if (checkTimer !== null) return;
    checkTimer = setTimeout(() => {
      checkTimer = null;
      lastUrl = location.href;
      ensureFloatingButton();
    }, delay);
  }

  const observer = new MutationObserver((mutations) => {
    if (location.href !== lastUrl) {
      scheduleCheck(200);
      return;
    }
    if (!showButton || document.getElementById(HOST_ID)) return;
    for (const m of mutations) {
      for (const node of m.addedNodes) {
        if (node.nodeType !== 1) continue;
        if (
          node.tagName === "VIDEO" ||
          (typeof node.querySelector === "function" && node.querySelector("video"))
        ) {
          scheduleCheck(300);
          return;
        }
      }
    }
  });

  if (document.documentElement) {
    observer.observe(document.documentElement, { childList: true, subtree: true });
  }

  // Follow the player while the page scrolls or its layout changes.
  window.addEventListener("scroll", schedulePosition, { capture: true, passive: true });
  window.addEventListener("resize", schedulePosition, { passive: true });
  document.addEventListener("fullscreenchange", schedulePosition);

  window.addEventListener("popstate", () => scheduleCheck(200));
  window.addEventListener("hashchange", () => scheduleCheck(200));
  window.addEventListener("yt-navigate-finish", () => scheduleCheck(200));
})();
