import { request as httpRequest, type IncomingMessage } from "node:http";
import { request as httpsRequest } from "node:https";
import { Readable } from "node:stream";
import type { NextRequest } from "next/server";

const storageURL = (process.env.S3_INTERNAL_URL || "http://rustfs:9000").replace(/\/$/, "");

function encodeS3(value: string) {
  return encodeURIComponent(value).replace(/[!'()*]/g, (character) =>
    `%${character.charCodeAt(0).toString(16).toUpperCase()}`,
  );
}

export async function GET(request: NextRequest, context: RouteContext<"/latch-downloads/[...path]">) {
  const { path } = await context.params;
  // SigV4 covers the public host and RFC 3986 query encoding; Next normalizes both.
  const source = new URL(request.url);
  const objectPath = path.map(encodeS3).join("/");
  const query = Array.from(source.searchParams.entries())
    .map(([key, value]) => `${encodeS3(key)}=${encodeS3(value)}`)
    .join("&");
  const target = new URL(`${storageURL}/latch-downloads/${objectPath}${query ? `?${query}` : ""}`);
  const headers: Record<string, string> = { host: request.headers.get("host") || source.host };
  const range = request.headers.get("range");
  if (range) headers.range = range;

  const upstream = await new Promise<IncomingMessage>((resolve, reject) => {
    const options = { method: "GET", headers };
    const upstreamRequest = target.protocol === "https:"
      ? httpsRequest(target, options, resolve)
      : httpRequest(target, options, resolve);
    upstreamRequest.on("error", reject);
    upstreamRequest.end();
  });
  const responseHeaders = new Headers();
  for (const [name, value] of Object.entries(upstream.headers)) {
    if (Array.isArray(value)) value.forEach((item) => responseHeaders.append(name, item));
    else if (value !== undefined) responseHeaders.set(name, value);
  }
  responseHeaders.delete("connection");
  responseHeaders.delete("transfer-encoding");
  responseHeaders.set("cache-control", "private, no-store");
  return new Response(Readable.toWeb(upstream) as ReadableStream, {
    status: upstream.statusCode || 502,
    statusText: upstream.statusMessage,
    headers: responseHeaders,
  });
}
