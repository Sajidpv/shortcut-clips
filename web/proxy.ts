import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

// Password gate for public deployments (Hugging Face Space). Active only when APP_PASSWORD is set,
// so local use is untouched. Covers pages and /api/* (the rewrite to the worker happens after this runs).
// Cookie-based (not HTTP Basic) so it works behind the Hugging Face proxy and in home-screen web apps.

const COOKIE = "sc_auth";
const LOGIN = "/_login";

async function tokenFor(password: string): Promise<string> {
  const data = new TextEncoder().encode(`shortcut-clips:${password}`);
  const hash = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, "0")).join("");
}

function safeEqual(a: string, b: string): boolean {
  const len = Math.max(a.length, b.length);
  let diff = a.length ^ b.length;
  for (let i = 0; i < len; i++) diff |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0);
  return diff === 0;
}

function loginPage(error: boolean, next: string): NextResponse {
  const esc = next.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const html = `<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Shortcut Clips</title>
<style>body{font-family:system-ui,sans-serif;background:#0b0b10;color:#eee;display:grid;place-items:center;min-height:100vh;margin:0}
form{background:#16161f;padding:28px;border-radius:14px;width:min(320px,88vw)}h1{font-size:20px;margin:0 0 16px}
input,button{width:100%;box-sizing:border-box;padding:12px;border-radius:8px;font-size:16px;border:1px solid #333}
input{background:#0b0b10;color:#eee;margin-bottom:12px}button{background:#8b5cf6;color:#fff;border:0;font-weight:600}
p{color:#f87171;font-size:14px;margin:0 0 12px}</style></head><body>
<form method="post" action="${LOGIN}"><h1>Shortcut Clips</h1>${error ? "<p>Wrong password.</p>" : ""}
<input type="hidden" name="next" value="${esc}">
<input type="password" name="password" placeholder="Password" autofocus autocomplete="current-password">
<button type="submit">Sign in</button></form></body></html>`;
  return new NextResponse(html, {
    status: error ? 401 : 200,
    headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" },
  });
}

// Absolute URL on the host the browser used (forwarded headers behind the HF proxy), not the internal 0.0.0.0:7860.
function absolute(req: NextRequest, path: string): string {
  const host = req.headers.get("x-forwarded-host") || req.headers.get("host") || req.nextUrl.host;
  const proto = (req.headers.get("x-forwarded-proto") || req.nextUrl.protocol.replace(":", "")).split(",")[0].trim();
  return `${proto}://${host}${path}`;
}

function safeNext(n: unknown): string {
  return typeof n === "string" && n.startsWith("/") && !n.startsWith("//") ? n : "/";
}

export async function proxy(req: NextRequest) {
  const password = process.env.APP_PASSWORD;
  if (!password) return NextResponse.next();
  const expected = await tokenFor(password);
  const { pathname, search } = req.nextUrl;

  if (pathname === LOGIN) {
    if (req.method === "POST") {
      const form = await req.formData().catch(() => null);
      const given = String(form?.get("password") ?? "");
      const next = safeNext(form?.get("next"));
      if (given && safeEqual(await tokenFor(given), expected)) {
        const res = new NextResponse(null, { status: 303, headers: { Location: absolute(req, next) } });
        const secure = req.headers.get("x-forwarded-proto") === "https" || req.nextUrl.protocol === "https:";
        res.cookies.set(COOKIE, expected, {
          httpOnly: true, path: "/", maxAge: 60 * 60 * 24 * 90,
          // SameSite=None lets it work inside the huggingface.co iframe too (needs Secure, i.e. https).
          sameSite: secure ? "none" : "lax", secure,
        });
        return res;
      }
      return loginPage(true, next);
    }
    return loginPage(false, safeNext(req.nextUrl.searchParams.get("next")));
  }

  if (safeEqual(req.cookies.get(COOKIE)?.value ?? "", expected)) return NextResponse.next();

  if (pathname.startsWith("/api/")) {
    return NextResponse.json({ detail: "Not signed in. Reload the page and enter the password." }, { status: 401 });
  }
  return NextResponse.redirect(absolute(req, `${LOGIN}?next=${encodeURIComponent(pathname + search)}`), 307);
}

export const config = { matcher: "/:path*" };
