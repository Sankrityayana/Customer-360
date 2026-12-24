import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

// Rewrites cannot carry headers, so the shared secret is added here, before the proxy call.
// The API refuses direct callers when it is configured, which is what stops a forged
// X-Forwarded-For from buying a fresh rate-limit budget.
export function middleware(request: NextRequest) {
  const secret = process.env.API_PROXY_SECRET;
  if (!secret) return NextResponse.next();

  const headers = new Headers(request.headers);
  headers.set("x-proxy-secret", secret);
  return NextResponse.next({ request: { headers } });
}

export const config = { matcher: "/api/:path*" };
