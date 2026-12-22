import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { clearCookie, installCookieStub, setCookie } from "./cookieStub";

import { api, ApiError, onSessionExpired } from "./api";

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const ok = (data: unknown) => jsonResponse(200, { success: true, data, message: "" });
const unauthorised = () =>
  jsonResponse(401, {
    success: false,
    data: null,
    message: "expired",
    error: { code: "TOKEN_EXPIRED", message: "access token has expired" },
  });

installCookieStub();

describe("api", () => {
  let calls: string[];

  beforeEach(() => {
    calls = [];
    setCookie("csrf_token=test-token");
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    onSessionExpired(null);
    clearCookie();
  });

  it("refreshes once and retries when the access token has expired", async () => {
    // The 15-minute token: without this the app goes quietly dead mid-session.
    const inits: RequestInit[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init: RequestInit) => {
        calls.push(url);
        inits.push(init);
        if (url.endsWith("/auth/refresh")) return ok({});
        return calls.filter((c) => c.endsWith("/customers/me")).length === 1
          ? unauthorised()
          : ok({ email: "a@example.com" });
      }),
    );

    const result = await api<{ email: string }>("/customers/me");

    expect(result.email).toBe("a@example.com");
    // Exact URLs, not endsWith: the /api/v1 prefix is what the Next rewrite proxies.
    expect(calls.filter((c) => c === "/api/v1/auth/refresh")).toHaveLength(1);
    expect(calls.filter((c) => c === "/api/v1/customers/me")).toHaveLength(2);
    // Without this the httpOnly cookie never travels and every request is anonymous.
    expect(inits.every((init) => init.credentials === "include")).toBe(true);
  });

  it("retries only once, so a broken session cannot loop", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        calls.push(url);
        return url.endsWith("/auth/refresh") ? ok({}) : unauthorised();
      }),
    );

    await expect(api("/customers/me")).rejects.toBeInstanceOf(ApiError);
    expect(calls.filter((c) => c === "/api/v1/customers/me")).toHaveLength(2);


  });

  it("tells the shell when the session cannot be recovered", async () => {
    const expired = vi.fn();
    onSessionExpired(expired);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.endsWith("/auth/refresh") ? jsonResponse(401, { success: false }) : unauthorised(),
      ),
    );

    await expect(api("/customers/me")).rejects.toBeInstanceOf(ApiError);
    expect(expired).toHaveBeenCalledTimes(1);
  });

  it("never retries the auth endpoints themselves", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        calls.push(url);
        return unauthorised();
      }),
    );

    await expect(api("/auth/login", { method: "POST" })).rejects.toBeInstanceOf(ApiError);
    expect(calls.filter((c) => c === "/api/v1/auth/refresh")).toHaveLength(0);
  });

  it("refreshes once for several parallel panels", async () => {
    // Three simultaneous refreshes would rotate the token three times and invalidate each other.
    let refreshed = 0;
    const seen = new Map<string, number>();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.endsWith("/auth/refresh")) {
          refreshed += 1;
          return ok({});
        }
        // First request to each endpoint fails; the retry after the refresh succeeds.
        const count = (seen.get(url) ?? 0) + 1;
        seen.set(url, count);
        return count === 1 ? unauthorised() : ok({});
      }),
    );

    await Promise.all([
      api("/customers/me").catch(() => null),
      api("/agent/queue").catch(() => null),
      api("/agent/cases").catch(() => null),
    ]);

    expect(refreshed).toBe(1);
  });
});
