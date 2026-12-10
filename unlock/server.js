/**
 * Local stand-in for Cloudflare Pages: static files plus /api/config and /api/verify.
 * Usage: node server.js
 * Optional: TARGET_POST_URL=https://x.com/<handle>/status/<id> node server.js
 */
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { presentConfig, publicPageConfig, verifyPostLink } from "./verify.js";

const root = path.dirname(fileURLToPath(import.meta.url));
const port = Number(process.env.PORT || 8787);

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
};

function readConfig() {
  const fileConfig = JSON.parse(fs.readFileSync(path.join(root, "config.json"), "utf8"));
  return presentConfig(fileConfig, process.env);
}

function sendJson(res, status, body) {
  const payload = JSON.stringify(body);
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "Content-Length": Buffer.byteLength(payload),
  });
  res.end(payload);
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url || "/", `http://${req.headers.host || "localhost"}`);

  if (req.method === "GET" && url.pathname === "/api/config") {
    sendJson(res, 200, publicPageConfig(readConfig()));
    return;
  }

  if (req.method === "POST" && url.pathname === "/api/verify") {
    let body = {};
    try {
      const chunks = [];
      for await (const chunk of req) chunks.push(chunk);
      const raw = Buffer.concat(chunks).toString("utf8").slice(0, 4000);
      body = raw ? JSON.parse(raw) : {};
    } catch {
      body = {};
    }
    const config = readConfig();
    const result = verifyPostLink({
      postUrl: body.postUrl,
      targetPostUrl: config.targetPostUrl,
    });
    if (result.ok) {
      result.subscribeFormUrl = config.subscribeFormUrl;
      result.followUrl = config.followUrl;
    }
    sendJson(res, 200, result);
    return;
  }

  if (req.method !== "GET" && req.method !== "HEAD") {
    sendJson(res, 405, { ok: false, reason: "method" });
    return;
  }

  let pathname = decodeURIComponent(url.pathname);
  if (pathname.endsWith("/")) pathname += "index.html";
  const hidden = pathname === "/server.js"
    || pathname === "/verify.test.mjs"
    || pathname === "/package.json"
    || pathname === "/wrangler.toml"
    || pathname.startsWith("/functions/");
  if (hidden) {
    sendJson(res, 404, { ok: false, reason: "not_found" });
    return;
  }
  const filePath = path.normalize(path.join(root, pathname));
  if (!filePath.startsWith(root) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
    sendJson(res, 404, { ok: false, reason: "not_found" });
    return;
  }
  const ext = path.extname(filePath);
  res.writeHead(200, { "Content-Type": TYPES[ext] || "application/octet-stream" });
  if (req.method === "HEAD") {
    res.end();
    return;
  }
  fs.createReadStream(filePath).pipe(res);
});

server.listen(port, () => {
  const config = readConfig();
  console.log(`unlock page http://127.0.0.1:${port}`);
  console.log(`target configured: ${config.configured} (${config.targetPostUrl})`);
});
