import { parseStatusUrl } from "./verify.js";

const REASONS = {
  bad_url: "Paste the post link. It looks like https://x.com/name/status/123",
  mismatch: "That doesn’t match the post you came from. Copy that post’s link and paste it here.",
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
  const profileUrl = result.followUrl || "https://x.com/dumbdevowais";
  follow.href = profileUrl;
  gateEl.hidden = true;
  unlockedEl.hidden = false;
  window.open(profileUrl, "_blank", "noopener");
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const parsed = parseStatusUrl(input.value);
  if (!parsed) {
    setStatus(REASONS.bad_url, true);
    return;
  }

  setStatus("Checking that link…", false);
  button.disabled = true;
  try {
    const response = await fetch("/api/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ postUrl: parsed.url }),
    });
    const result = await response.json();
    if (result.ok && result.subscribeFormUrl) {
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
