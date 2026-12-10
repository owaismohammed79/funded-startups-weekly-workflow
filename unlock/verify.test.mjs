/**
 * Live checks against public posts. No X API key.
 * Quote:  https://x.com/dumbdevowais/status/2129527323250893140
 *         quotes https://x.com/pranvtwt/status/2128897218849693792
 * Link:   https://x.com/dumbdevowais/status/2114967260855144833
 *         links  https://x.com/0xSigil/status/2114930717092454489
 */
import assert from "node:assert/strict";
import test from "node:test";
import { parseStatusUrl, verifyQuote } from "./verify.js";

const QUOTE = "https://x.com/dumbdevowais/status/2129527323250893140";
const QUOTED = "https://x.com/pranvtwt/status/2128897218849693792";
const LINKER = "https://twitter.com/dumbdevowais/status/2114967260855144833?s=20";
const LINKED = "https://x.com/0xSigil/status/2114930717092454489";

test("accepts x.com and twitter.com status URLs only", () => {
  assert.equal(parseStatusUrl(QUOTE).id, "2129527323250893140");
  assert.equal(parseStatusUrl("  https://twitter.com/jack/status/20/  ").handle, "jack");
  assert.equal(parseStatusUrl("https://x.com/jack/status/20?s=20").id, "20");
  assert.equal(parseStatusUrl("https://example.com/jack/status/20"), null);
  assert.equal(parseStatusUrl("https://x.com/jack"), null);
  assert.equal(parseStatusUrl("https://x.com/home"), null);
  assert.equal(parseStatusUrl("not a url"), null);
});

test("a real quote post verifies", async () => {
  const result = await verifyQuote({ postUrl: QUOTE, targetPostUrl: QUOTED });
  assert.deepEqual(result, { ok: true });
});

test("a real post that includes the link verifies", async () => {
  const result = await verifyQuote({ postUrl: LINKER, targetPostUrl: LINKED });
  assert.equal(result.ok, true);
});

test("an unrelated public post does not verify", async () => {
  const result = await verifyQuote({
    postUrl: "https://x.com/jack/status/20",
    targetPostUrl: QUOTED,
  });
  assert.deepEqual(result, { ok: false, reason: "not_a_quote" });
});

test("pasting the original post does not verify", async () => {
  const result = await verifyQuote({ postUrl: QUOTED, targetPostUrl: QUOTED });
  assert.deepEqual(result, { ok: false, reason: "same_post" });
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
});
