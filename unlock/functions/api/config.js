import { presentConfig, publicPageConfig } from "../../verify.js";

async function fileConfig(context) {
  const asset = await context.env.ASSETS.fetch(new URL("/config.json", context.request.url));
  if (!asset.ok) throw new Error("config.json is missing from the site");
  return asset.json();
}

export async function onRequestGet(context) {
  const config = presentConfig(await fileConfig(context), context.env);
  return Response.json(publicPageConfig(config), { headers: { "Cache-Control": "no-store" } });
}
