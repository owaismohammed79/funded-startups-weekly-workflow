import { isOwnerPost, parseStatusUrl } from "./verify.js";

const REASONS = {
  bad_url: "Paste the link to your quote post. It looks like https://x.com/name/status/123",
  not_found: "X didn’t return that post. Paste the link to your quote.",
  not_a_quote: "That post doesn’t quote the one this list is for.",
  same_post: "Paste the link to your quote post, not the original.",
  unconfigured: "This page isn’t ready yet.",
  lookup_failed: "The check didn’t go through. Wait a moment and try again.",
};

const setupEl = document.querySelector("#setup");
const gateEl = document.querySelector("#gate");
const unlockedEl = document.querySelector("#unlocked");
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

function showUnlocked(result) {
  subscribe.href = result.subscribeFormUrl;
  follow.href = result.followUrl;
  gateEl.hidden = true;
  unlockedEl.hidden = false;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const parsed = parseStatusUrl(input.value);
  if (!parsed) {
    setStatus(REASONS.bad_url, true);
    return;
  }
  if (isOwnerPost(parsed)) {
    setStatus(REASONS.same_post, true);
    return;
  }

  setStatus("Checking that post…", false);
  button.disabled = true;
  try {
    const response = await fetch("/api/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ postUrl: parsed.url }),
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

fetch("/api/config", { cache: "no-store" })
  .then((response) => {
    if (!response.ok) throw new Error("config");
    return response.json();
  })
  .then((config) => {
    if (!config.configured) {
      setupEl.hidden = false;
      return;
    }
    gateEl.hidden = false;
    input.focus();
  })
  .catch(() => {
    setupEl.hidden = false;
  });
