import { presentConfig, verifyPostLink } from "../../verify.js";

async function fileConfig(context) {
  const asset = await context.env.ASSETS.fetch(new URL("/config.json", context.request.url));
  if (!asset.ok) throw new Error("config.json is missing from the site");
  return asset.json();
}

export async function onRequestPost(context) {
  let body = {};
  try {
    body = await context.request.json();
  } catch {
    body = {};
  }
  const config = presentConfig(await fileConfig(context), context.env);
  const result = verifyPostLink({
    postUrl: body.postUrl,
    targetPostUrl: config.targetPostUrl,
  });
  if (result.ok) {
    result.subscribeFormUrl = config.subscribeFormUrl;
    result.followUrl = config.followUrl;
  }
  return Response.json(result, { headers: { "Cache-Control": "no-store" } });
}
