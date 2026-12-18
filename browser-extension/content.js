(() => {
  const HOST_ID = "video-indirici-floating-host";
  let showButton = true;
  let preferredMediaType = "mp4";
  let preferredQuality = "En İyi";
  let buttonEl = null;
  let hostEl = null;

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

  function hasLargeVideoElement() {
    const videos = document.querySelectorAll("video");
    for (const v of videos) {
      const rect = v.getBoundingClientRect();
      if (rect.width >= 260 && rect.height >= 160) {
        return true;
      }
    }
    return false;
  }

  function ensureFloatingButton() {
    if (!showButton) {
      removeFloatingButton();
      return;
    }

    const shouldShow = isSupportedVideoPage() || hasLargeVideoElement();
    if (!shouldShow) {
      removeFloatingButton();
      return;
    }

    if (document.getElementById(HOST_ID)) return;

    hostEl = document.createElement("div");
    hostEl.id = HOST_ID;
    hostEl.style.position = "fixed";
    hostEl.style.right = "18px";
    hostEl.style.bottom = "18px";
    hostEl.style.zIndex = "2147483647";

    const shadow = hostEl.attachShadow({ mode: "open" });
    shadow.innerHTML = `
      <style>
        button {
          display: flex;
          align-items: center;
          gap: 6px;
          padding: 9px 14px;
          border: none;
          border-radius: 999px;
          background: #2563eb;
          color: #ffffff;
          font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
          font-size: 13px;
          font-weight: 600;
          cursor: pointer;
          box-shadow: 0 4px 14px rgba(0, 0, 0, 0.35);
          transition: transform 0.15s ease, background 0.15s ease, opacity 0.15s ease;
          opacity: 0.92;
        }
        button:hover {
          background: #1d4ed8;
          transform: translateY(-1px);
          opacity: 1;
        }
        button:disabled {
          cursor: default;
          opacity: 0.8;
        }
      </style>
      <button type="button" title="Video İndirici uygulamasına gönder">⬇ İndir</button>
    `;

    buttonEl = shadow.querySelector("button");
    buttonEl.addEventListener("click", handleDownloadClick);
    document.documentElement.appendChild(hostEl);
  }

  function removeFloatingButton() {
    const existing = document.getElementById(HOST_ID);
    if (existing) existing.remove();
    hostEl = null;
    buttonEl = null;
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
          buttonEl.style.background = "#2563eb";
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

  window.addEventListener("popstate", () => scheduleCheck(200));
  window.addEventListener("hashchange", () => scheduleCheck(200));
  window.addEventListener("yt-navigate-finish", () => scheduleCheck(200));
})();
