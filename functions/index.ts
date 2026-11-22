import { relayWebSockets } from "./websocket.mjs";

const UPSTREAM_HTTP = "http://8.163.123.207";
const UPSTREAM_WS = "ws://8.163.123.207";
const API_TIMEOUT_MS = 120_000;

const HOP_BY_HOP = new Set([
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
  "host",
  "content-length",
]);

// The gateway rewrites the function-name segment with platform-specific
// prefixes. Take the path from the first /api/ or /ws/ segment onward.
function logicalPath(request: Request): string {
  const pathname = new URL(request.url).pathname;
  console.log("fnh-proxy request:", request.method, pathname);
  const match = /(\/(?:api|ws)\/.*)$/.exec(pathname);
  return match ? match[1] : pathname;
}

function jsonResponse(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

async function proxyApi(request: Request, suffix: string): Promise<Response> {
  const url = new URL(request.url);
  const upstream = new URL(UPSTREAM_HTTP + suffix + url.search);
  const headers = new Headers(request.headers);

  const remoteIp = headers.get("remoteip");
  if (remoteIp) {
    const prior = headers.get("x-forwarded-for");
    headers.set("x-forwarded-for", prior ? `${remoteIp}, ${prior}` : remoteIp);
    headers.set("x-real-ip", remoteIp);
  }
  for (const name of ["remoteip", "original-host", "req-start-time"]) headers.delete(name);

  for (const name of HOP_BY_HOP) headers.delete(name);
  headers.set("host", upstream.host);

  const init: RequestInit = {
    method: request.method,
    headers,
    redirect: "manual",
    signal: AbortSignal.timeout(API_TIMEOUT_MS),
  };
  if (request.method !== "GET" && request.method !== "HEAD") {
    init.body = request.body;
  }

  const response = await fetch(upstream, init);
  const responseHeaders = new Headers(response.headers);
  for (const name of HOP_BY_HOP) responseHeaders.delete(name);
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers: responseHeaders,
  });
}

function upgradeWebSocket(request: Request, suffix: string): Response {
  const url = new URL(request.url);
  const siteOrigin = `${url.protocol}//${url.host}`;
  const origin = request.headers.get("origin");
  if (origin && origin !== siteOrigin) {
    return jsonResponse({ error: "cross_origin_websocket" }, 403);
  }

  const { socket, response } = Deno.upgradeWebSocket(request);
  const upstreamUrl = UPSTREAM_WS + suffix + url.search;
  relayWebSockets(socket, () => new WebSocket(upstreamUrl), {
    connectTimeoutMs: 10_000,
    maxDurationMs: 300_000,
    maxMessages: 200_000,
    maxMessageBytes: 256 * 1024,
    maxBufferedBytes: 512 * 1024,
  });
  return response;
}

function handler(request: Request): Response | Promise<Response> {
  const path = logicalPath(request);

  if (path.startsWith("/ws/")) {
    console.log("fnh-proxy ws headers:", JSON.stringify([...request.headers.entries()]));
    try {
      return upgradeWebSocket(request, path);
    } catch (error) {
      return jsonResponse({ error: "websocket_upgrade_failed", detail: String(error) }, 400);
    }
  }
  if (path.startsWith("/api/")) return proxyApi(request, path);
  return jsonResponse({ error: "not_found" }, 404);
}

Deno.serve(handler);
