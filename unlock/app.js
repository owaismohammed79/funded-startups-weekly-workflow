const REASONS = {
  bad_url: "Use a full post link on x.com or twitter.com, like https://x.com/name/status/123…",
  not_found: "X didn’t return that post. It may be private, deleted, or a plain repost. Quote the post above, or publish one that includes its link, then paste that new link.",
  not_a_quote: "That post doesn’t quote the post above or include its link.",
  same_post: "That’s the original post. Paste the link to your quote, or to your own post that includes it.",
  unconfigured: "The post to quote isn’t set on this page yet.",
  lookup_failed: "The check didn’t go through. Wait a moment and try again.",
};

const setupEl = document.querySelector("#setup");
const gateEl = document.querySelector("#gate");
const unlockedEl = document.querySelector("#unlocked");
const targetLink = document.querySelector("#target-link");
const form = document.querySelector("#check-form");
const input = document.querySelector("#post-url");
const button = document.querySelector("#check-button");
const statusEl = document.querySelector("#status");
const subscribe = document.querySelector("#subscribe");
const follow = document.querySelector("#follow");

function setStatus(message, isError) {
  statusEl.textContent = message || "";
  statusEl.classList.toggle("error", Boolean(isError));
}

async function loadConfig() {
  const response = await fetch("/api/config", { cache: "no-store" });
  if (!response.ok) throw new Error("config");
  return response.json();
}

function showUnlocked(result) {
  subscribe.href = result.subscribeFormUrl;
  follow.href = result.followUrl;
  gateEl.hidden = true;
  unlockedEl.hidden = false;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  setStatus("Checking that post…", false);
  button.disabled = true;
  try {
    const response = await fetch("/api/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ postUrl: input.value }),
    });
    const result = await response.json();
    if (result.ok && result.subscribeFormUrl && result.followUrl) {
      setStatus("", false);
      showUnlocked(result);
      return;
    }
    setStatus(REASONS[result.reason] || REASONS.lookup_failed, true);
  } catch {
    setStatus(REASONS.lookup_failed, true);
  } finally {
    button.disabled = false;
  }
});

loadConfig()
  .then((config) => {
    if (!config.configured) {
      setupEl.hidden = false;
      return;
    }
    targetLink.href = config.targetPostUrl;
    targetLink.textContent = config.targetPostUrl;
    gateEl.hidden = false;
    input.focus();
  })
  .catch(() => {
    setupEl.hidden = false;
    setupEl.querySelector("p").textContent =
      "The check service isn’t running. Deploy this folder on Cloudflare Pages so /api/verify is available. GitHub Pages alone can’t do that check.";
  });
