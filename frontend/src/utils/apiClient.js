let cachedToken = null;
let tokenPromise = null;

function readMetaToken() {
  if (typeof document === "undefined") return "";
  const el = document.querySelector('meta[name="si-api-token"]');
  return el ? (el.getAttribute("content") || "").trim() : "";
}

export async function getApiToken(apiBase = "") {
  const metaTok = readMetaToken();
  if (metaTok) {
    cachedToken = metaTok;
    return metaTok;
  }
  if (cachedToken) return cachedToken;
  if (!tokenPromise) {
    const rawFetch = window.__nativeFetch || window.fetch.bind(window);
    tokenPromise = rawFetch(`${apiBase}/api/auth/session`, { method: "GET" })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        cachedToken = d?.token || "";
        return cachedToken;
      })
      .catch(() => "")
      .finally(() => {
        tokenPromise = null;
      });
  }
  return tokenPromise;
}

export function isLocalApiUrl(urlStr) {
  if (!urlStr) return false;
  if (urlStr.startsWith("/api/")) return true;
  try {
    const parsed = new URL(urlStr, window.location.origin);
    return (
      (parsed.hostname === "127.0.0.1" || parsed.hostname === "localhost") &&
      parsed.pathname.startsWith("/api/")
    );
  } catch {
    return false;
  }
}

export function installApiAuthFetch() {
  if (typeof window === "undefined" || window.__siFetchInstalled) return;
  const nativeFetch = window.fetch.bind(window);
  window.__nativeFetch = nativeFetch;
  window.__siFetchInstalled = true;

  window.fetch = async (input, init = {}) => {
    const urlStr = typeof input === "string" ? input : input?.url || "";
    if (!isLocalApiUrl(urlStr) || urlStr.includes("/api/auth/session")) {
      return nativeFetch(input, init);
    }
    const base = urlStr.startsWith("http") ? new URL(urlStr).origin : "";
    const tok = await getApiToken(base);
    if (!tok) return nativeFetch(input, init);

    const headers = new Headers(init?.headers || (input instanceof Request ? input.headers : undefined));
    if (!headers.has("X-SI-Token")) {
      headers.set("X-SI-Token", tok);
    }
    return nativeFetch(input, { ...init, headers });
  };
}
