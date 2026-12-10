/**
 * Confirm a public post quotes or links a target post.
 * Uses X's public oEmbed endpoint (no API key). Quote cards show up there
 * only as t.co links, so those redirects are followed server-side.
 * Plain reposts are not visible on oEmbed and will not pass.
 */

const REDIRECT_HOSTS = new Set([
  "t.co",
  "x.com",
  "twitter.com",
  "mobile.twitter.com",
  "mobile.x.com",
]);

const USER_AGENT = "repost-to-unlock/1.0";
const OWNER_HANDLE = "dumbdevowais";

/**
 * Share links arrive as x.com, twitter.com, or mobile.* with ?s=20&t=…,
 * a hash, or a trailing /photo/1. Keep handle + status id only.
 */
export function parseStatusUrl(raw) {
  if (typeof raw !== "string") return null;
  let trimmed = raw.trim();
  if (!trimmed || trimmed.length > 4000) return null;
  if (!/^https?:\/\//i.test(trimmed)) trimmed = `https://${trimmed}`;

  let url;
  try {
    url = new URL(trimmed);
  } catch {
    return null;
  }

  const host = url.hostname.toLowerCase().replace(/^www\./, "");
  if (!/^(?:mobile\.)?(?:x|twitter)\.com$/.test(host)) return null;

  const match = url.pathname.match(/^\/([A-Za-z0-9_]{1,15})\/status\/(\d+)(?:\/.*)?$/);
  if (!match) return null;

  const handle = match[1];
  const id = match[2];
  return { handle, id, url: `https://x.com/${handle}/status/${id}` };
}

export function isOwnerPost(post) {
  return Boolean(post) && post.handle.toLowerCase() === OWNER_HANDLE;
}

export function presentConfig(fileConfig, env = {}) {
  const parsed = parseStatusUrl(String(env.TARGET_POST_URL || fileConfig.targetPostUrl || ""));
  return {
    targetPostUrl: parsed ? parsed.url : "",
    subscribeFormUrl: fileConfig.subscribeFormUrl || "",
    followUrl: fileConfig.followUrl || "https://x.com/intent/follow?screen_name=dumbdevowais",
    configured: Boolean(parsed),
  };
}

/** What the page is allowed to see. The post URL stays on the server. */
export function publicPageConfig(config) {
  return { configured: Boolean(config && config.configured) };
}

function collectStatusIds(html) {
  const ids = new Set();
  const re =
    /https?:\/\/(?:www\.)?(?:x|twitter|mobile\.twitter)\.com\/(?:i\/status\/|[A-Za-z0-9_]{1,15}\/status\/)(\d+)/gi;
  let match;
  while ((match = re.exec(html || ""))) ids.add(match[1]);
  return ids;
}

function collectTcoLinks(html) {
  const links = new Set();
  const re = /https:\/\/t\.co\/[A-Za-z0-9]+/g;
  let match;
  while ((match = re.exec(html || ""))) links.add(match[0]);
  return [...links].slice(0, 6);
}

function hostOf(urlString) {
  try {
    return new URL(urlString).hostname.replace(/^www\./i, "").toLowerCase();
  } catch {
    return "";
  }
}

async function resolveTco(startUrl, fetchImpl) {
  let current = startUrl;
  for (let hop = 0; hop < 5; hop += 1) {
    const already = parseStatusUrl(current);
    if (already) return already.id;
    if (!REDIRECT_HOSTS.has(hostOf(current))) return null;

    let response;
    try {
      response = await fetchImpl(current, {
        method: "GET",
        redirect: "manual",
        headers: { "User-Agent": USER_AGENT },
      });
    } catch {
      return null;
    }

    const location = response.headers.get("location");
    if (location && response.status >= 300 && response.status < 400) {
      try {
        current = new URL(location, current).toString();
      } catch {
        return null;
      }
      continue;
    }

    if (response.status === 200 && hostOf(current) === "t.co") {
      const text = (await response.text()).slice(0, 4000);
      const meta = text.match(/url=(https?:\/\/[^"'>\s]+)/i);
      if (meta) {
        current = meta[1].replace(/&amp;/g, "&");
        continue;
      }
    }
    return null;
  }
  return parseStatusUrl(current)?.id || null;
}

export async function verifyQuote({ postUrl, targetPostUrl, fetchImpl = globalThis.fetch }) {
  const target = parseStatusUrl(targetPostUrl || "");
  if (!target) return { ok: false, reason: "unconfigured" };

  const post = parseStatusUrl(postUrl || "");
  if (!post) return { ok: false, reason: "bad_url" };
  if (post.id === target.id || isOwnerPost(post)) return { ok: false, reason: "same_post" };

  const endpoint =
    "https://publish.x.com/oembed?" +
    new URLSearchParams({ url: post.url, omit_script: "true" }).toString();

  let response;
  try {
    response = await fetchImpl(endpoint, {
      headers: { Accept: "application/json", "User-Agent": USER_AGENT },
    });
  } catch {
    return { ok: false, reason: "lookup_failed" };
  }

  if (response.status === 404) return { ok: false, reason: "not_found" };
  if (!response.ok) return { ok: false, reason: "lookup_failed" };

  let html = "";
  try {
    const data = await response.json();
    html = typeof data.html === "string" ? data.html : "";
  } catch {
    return { ok: false, reason: "lookup_failed" };
  }
  if (!html) return { ok: false, reason: "not_found" };

  const referenced = collectStatusIds(html);
  referenced.delete(post.id);
  if (referenced.has(target.id)) return { ok: true };

  for (const link of collectTcoLinks(html)) {
    const id = await resolveTco(link, fetchImpl);
    if (id && id !== post.id && id === target.id) return { ok: true };
  }

  return { ok: false, reason: "not_a_quote" };
}
