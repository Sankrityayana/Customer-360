import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { clearCookie, installCookieStub, setCookie } from "./cookieStub";

import { ApiError } from "./api";
import { currentSession, ensureCsrf, patch, post } from "./session";

const ok = (data: unknown) =>
  new Response(JSON.stringify({ success: true, data, message: "" }), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });

installCookieStub();

describe("ensureCsrf", () => {
  beforeEach(() => {
    clearCookie();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    clearCookie();
  });

  it("fetches a token when the cookie is missing", async () => {
    // A first-time visitor has no cookie, so the first write was refused with an empty header.
    const urls: string[] = [];
    const fetchMock = vi.fn(async (url: string) => {
      urls.push(url);
      setCookie("csrf_token=fresh-token");
      return ok({ csrf_token: "fresh-token" });
    });
    vi.stubGlobal("fetch", fetchMock);

    await expect(ensureCsrf()).resolves.toBe("fresh-token");
    expect(urls).toEqual(["/api/v1/auth/csrf"]);
  });

  it("does not fetch again when the cookie is already there", async () => {
    setCookie("csrf_token=existing");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    await expect(ensureCsrf()).resolves.toBe("existing");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("sends the token in the header on a write", async () => {
    setCookie("csrf_token=existing");
    const calls: RequestInit[] = [];
    const urls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init: RequestInit) => {
        urls.push(url);
        calls.push(init);
        return ok({ id: "1" });
      }),
    );

    await post("/cases", { case_type: "DISPUTE" });

    expect(urls[0]).toBe("/api/v1/cases");
    expect((calls[0].headers as Record<string, string>)["X-CSRF-Token"]).toBe("existing");
    expect(calls[0].credentials).toBe("include");
  });
});

describe("write helpers", () => {
  installCookieStub();

  afterEach(() => {
    vi.unstubAllGlobals();
    clearCookie();
  });

  it("sends a JSON content type, or the API rejects the body", async () => {
    setCookie("csrf_token=existing");
    const calls: RequestInit[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_url: string, init: RequestInit) => {
        calls.push(init);
        return ok({ id: "1" });
      }),
    );

    await post("/cases", { case_type: "DISPUTE" });

    expect((calls[0].headers as Record<string, string>)["Content-Type"]).toBe("application/json");
  });

  it("patch sends the method, the body and the token", async () => {
    setCookie("csrf_token=existing");
    const calls: { url: string; init: RequestInit }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init: RequestInit) => {
        calls.push({ url, init });
        return ok({ ok: true });
      }),
    );

    await patch("/customers/me", { full_name: "Ada" });

    expect(calls[0].url).toBe("/api/v1/customers/me");
    expect(calls[0].init.method).toBe("PATCH");
    expect(calls[0].init.body).toBe(JSON.stringify({ full_name: "Ada" }));
    expect((calls[0].init.headers as Record<string, string>)["X-CSRF-Token"]).toBe("existing");
  });
});

describe("currentSession", () => {
  installCookieStub();

  afterEach(() => {
    vi.unstubAllGlobals();
    clearCookie();
  });

  const respond = (status: number, body: unknown) =>
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });

  it("returns null when the API says the caller is not authenticated", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => respond(401, { success: false, error: { code: "NOT_AUTHENTICATED", message: "no" } })));

    await expect(currentSession()).resolves.toBeNull();
  });

  it("throws when the server cannot be reached, rather than claiming signed out", async () => {
    // A Render cold start must not tell a signed-in user to sign in.
    vi.stubGlobal("fetch", vi.fn(async () => respond(502, { success: false, error: { code: "BAD_GATEWAY", message: "down" } })));

    await expect(currentSession()).rejects.toBeInstanceOf(ApiError);
  });
});
