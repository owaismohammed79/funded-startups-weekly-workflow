/**
 * The pasted link must be the same post as targetPostUrl.
 * Share-link extras (query, hash, /photo/1, mobile hosts) are ignored.
 */
import assert from "node:assert/strict";
import test from "node:test";
import { parseStatusUrl, presentConfig, publicPageConfig, verifyPostLink } from "./verify.js";

const TARGET = "https://x.com/dumbdevowais/status/2131018970795049348";

test("normalizes share links down to handle and status id", () => {
  assert.equal(parseStatusUrl(TARGET).id, "2131018970795049348");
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
  const longQuery = `${TARGET}?a=${"x".repeat(800)}&s=20`;
  assert.equal(parseStatusUrl(longQuery).id, "2131018970795049348");
  assert.equal(parseStatusUrl("https://example.com/jack/status/20"), null);
  assert.equal(parseStatusUrl("https://x.com/jack"), null);
  assert.equal(parseStatusUrl("https://x.com/home"), null);
  assert.equal(parseStatusUrl("not a url"), null);
});

test("a query string on the configured post still counts as set", () => {
  const config = presentConfig({
    targetPostUrl: `${TARGET}?a=tracking&s=20`,
    subscribeFormUrl: "https://example.com/form",
  });
  assert.equal(config.configured, true);
  assert.equal(config.targetPostUrl, TARGET);
  assert.deepEqual(publicPageConfig(config), { configured: true });
});

test("a share link of the original post matches", () => {
  const result = verifyPostLink({
    postUrl: `https://mobile.twitter.com/dumbdevowais/status/2131018970795049348?s=20&t=abc`,
    targetPostUrl: `${TARGET}/photo/1#reply`,
  });
  assert.deepEqual(result, { ok: true });
});

test("a different post does not match", () => {
  const result = verifyPostLink({
    postUrl: "https://x.com/jack/status/20?s=20",
    targetPostUrl: TARGET,
  });
  assert.deepEqual(result, { ok: false, reason: "mismatch" });
});

test("another post by the same account does not match", () => {
  const result = verifyPostLink({
    postUrl: "https://x.com/dumbdevowais/status/2129527323250893140?s=20",
    targetPostUrl: TARGET,
  });
  assert.deepEqual(result, { ok: false, reason: "mismatch" });
});

test("placeholder target is unconfigured", () => {
  const result = verifyPostLink({
    postUrl: TARGET,
    targetPostUrl: "https://x.com/dumbdevowais/status/REPLACE_WITH_POST_ID",
  });
  assert.deepEqual(result, { ok: false, reason: "unconfigured" });
  assert.equal(
    presentConfig({ targetPostUrl: "https://x.com/dumbdevowais/status/REPLACE_WITH_POST_ID" }).configured,
    false,
  );
});
