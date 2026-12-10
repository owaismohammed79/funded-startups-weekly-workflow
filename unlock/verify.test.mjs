/**
 * Live checks against public posts. No X API key.
 * A quote by someone else: https://x.com/pranvtwt/status/2128897218849693792
 * quotes https://x.com/i/status/2128544134579564565
 * Posts by @dumbdevowais are rejected before that check.
 */
import assert from "node:assert/strict";
import test from "node:test";
import { parseStatusUrl, presentConfig, publicPageConfig, verifyQuote } from "./verify.js";

const QUOTE = "https://x.com/pranvtwt/status/2128897218849693792";
const QUOTED = "https://x.com/i/status/2128544134579564565";
const OWAIS = "https://x.com/dumbdevowais/status/2129527323250893140";

test("normalizes share links down to handle and status id", () => {
  assert.equal(parseStatusUrl(QUOTE).id, "2128897218849693792");
  assert.equal(parseStatusUrl("  https://twitter.com/jack/status/20/  ").handle, "jack");
  assert.equal(
    parseStatusUrl("https://x.com/jack/status/20?s=20&t=abc").url,
    "https://x.com/jack/status/20",
  );
  assert.equal(
    parseStatusUrl("https://mobile.twitter.com/someone/status/123?s=20&t=abc").url,
    "https://x.com/someone/status/123",
  );
  assert.equal(
    parseStatusUrl("https://www.x.com/someone/status/123/photo/1").url,
    "https://x.com/someone/status/123",
  );
  assert.equal(
    parseStatusUrl("https://mobile.x.com/someone/status/99/video/1#reply").id,
    "99",
  );
  const longQuery = `https://x.com/dumbdevowais/status/2131018970795049348?a=${"x".repeat(800)}&s=20`;
  assert.equal(parseStatusUrl(longQuery).id, "2131018970795049348");
  assert.equal(parseStatusUrl("https://example.com/jack/status/20"), null);
  assert.equal(parseStatusUrl("https://x.com/jack"), null);
  assert.equal(parseStatusUrl("https://x.com/home"), null);
  assert.equal(parseStatusUrl("not a url"), null);
});

test("a query string on the configured post still counts as set", () => {
  const config = presentConfig({
    targetPostUrl: "https://x.com/dumbdevowais/status/2131018970795049348?a=tracking&s=20",
    subscribeFormUrl: "https://example.com/form",
  });
  assert.equal(config.configured, true);
  assert.equal(config.targetPostUrl, "https://x.com/dumbdevowais/status/2131018970795049348");
  assert.deepEqual(publicPageConfig(config), { configured: true });
});

test("a real quote post verifies, including share-link query strings", async () => {
  const result = await verifyQuote({
    postUrl: `${QUOTE}?s=20&t=abc`,
    targetPostUrl: "https://mobile.twitter.com/i/status/2128544134579564565?s=20",
  });
  assert.deepEqual(result, { ok: true });
});

test("an unrelated public post does not verify", async () => {
  const result = await verifyQuote({
    postUrl: "https://x.com/jack/status/20",
    targetPostUrl: QUOTED,
  });
  assert.deepEqual(result, { ok: false, reason: "not_a_quote" });
});

test("pasting the original post does not verify", async () => {
  const result = await verifyQuote({
    postUrl: `${QUOTED}?s=20`,
    targetPostUrl: QUOTED,
  });
  assert.deepEqual(result, { ok: false, reason: "same_post" });
});

test("any post by dumbdevowais is rejected", async () => {
  const result = await verifyQuote({
    postUrl: "https://twitter.com/dumbdevowais/status/2129527323250893140?s=20&t=abc",
    targetPostUrl: QUOTED,
  });
  assert.deepEqual(result, { ok: false, reason: "same_post" });
  assert.equal(result.ok, false);
  assert.notEqual(parseStatusUrl(OWAIS).id, parseStatusUrl(QUOTED).id);
});

test("a missing post does not verify", async () => {
  const result = await verifyQuote({
    postUrl: "https://x.com/jack/status/999999999999999999",
    targetPostUrl: QUOTED,
  });
  assert.equal(result.ok, false);
  assert.ok(result.reason === "not_found" || result.reason === "lookup_failed");
});

test("placeholder target is unconfigured", async () => {
  const result = await verifyQuote({
    postUrl: QUOTE,
    targetPostUrl: "https://x.com/dumbdevowais/status/REPLACE_WITH_POST_ID",
  });
  assert.deepEqual(result, { ok: false, reason: "unconfigured" });
  assert.equal(
    presentConfig({ targetPostUrl: "https://x.com/dumbdevowais/status/REPLACE_WITH_POST_ID" }).configured,
    false,
  );
});
