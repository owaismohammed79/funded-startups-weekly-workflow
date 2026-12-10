/**
 * Confirm the pasted link is the same post as targetPostUrl.
 * Share links are normalized first. No X API key and no follow step.
 */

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

export function presentConfig(fileConfig, env = {}) {
  const parsed = parseStatusUrl(String(env.TARGET_POST_URL || fileConfig.targetPostUrl || ""));
  return {
    targetPostUrl: parsed ? parsed.url : "",
    subscribeFormUrl: fileConfig.subscribeFormUrl || "",
    followUrl: fileConfig.followUrl || "https://x.com/dumbdevowais",
    configured: Boolean(parsed),
  };
}

/** What the page is allowed to see. The post URL stays on the server. */
export function publicPageConfig(config) {
  return { configured: Boolean(config && config.configured) };
}

export function verifyPostLink({ postUrl, targetPostUrl }) {
  const target = parseStatusUrl(targetPostUrl || "");
  if (!target) return { ok: false, reason: "unconfigured" };

  const post = parseStatusUrl(postUrl || "");
  if (!post) return { ok: false, reason: "bad_url" };
  if (post.id !== target.id) return { ok: false, reason: "mismatch" };
  return { ok: true };
}
