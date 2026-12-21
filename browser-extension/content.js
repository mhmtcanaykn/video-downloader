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
        @keyframes vi-pop {
          0% { transform: scale(0.6); opacity: 0; }
          70% { transform: scale(1.08); opacity: 1; }
          100% { transform: scale(1); }
        }
        @keyframes vi-pulse {
          0% { box-shadow: 0 0 0 0 rgba(37, 99, 235, 0.65), 0 6px 20px rgba(0, 0, 0, 0.45); }
          70% { box-shadow: 0 0 0 14px rgba(37, 99, 235, 0), 0 6px 20px rgba(0, 0, 0, 0.45); }
          100% { box-shadow: 0 0 0 0 rgba(37, 99, 235, 0), 0 6px 20px rgba(0, 0, 0, 0.45); }
        }
        button {
          display: flex;
          align-items: center;
          gap: 8px;
          padding: 12px 22px;
          border: 2px solid rgba(255, 255, 255, 0.9);
          border-radius: 999px;
          background: linear-gradient(135deg, #3b82f6 0%, #1d4ed8 100%);
          color: #ffffff;
          font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
          font-size: 16px;
          font-weight: 700;
          letter-spacing: 0.2px;
          text-shadow: 0 1px 2px rgba(0, 0, 0, 0.35);
          cursor: pointer;
          /* Pop in, then pulse three times to draw the eye, then stay still. */
          animation: vi-pop 0.35s ease-out, vi-pulse 1.6s ease-out 0.35s 3;
          box-shadow: 0 6px 20px rgba(0, 0, 0, 0.45);
          transition: transform 0.15s ease, filter 0.15s ease;
        }
        button:hover {
          transform: scale(1.06);
          filter: brightness(1.12);
        }
        button:active {
          transform: scale(0.97);
        }
        button:focus-visible {
          outline: 3px solid #facc15;
          outline-offset: 2px;
        }
        button:disabled {
          cursor: default;
          animation: none;
          filter: none;
          transform: none;
        }
      </style>
      <button type="button" title="Video İndirici uygulamasına gönder">⬇ İndir</button>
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
    buttonEl.textContent = "Gönderiliyor...";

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
          buttonEl.textContent = errText.includes("kapalı")
            ? "Uygulama kapalı"
            : "Hata oluştu";
          buttonEl.title = errText;
          buttonEl.style.background = "#b91c1c";
        } else {
          buttonEl.textContent = "Gönderildi ✓";
          buttonEl.title = "Video İndirici uygulamasına gönder";
          buttonEl.style.background = "#15803d";
        }

        setTimeout(() => {
          if (!buttonEl) return;
          buttonEl.disabled = false;
          buttonEl.textContent = "⬇ İndir";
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
