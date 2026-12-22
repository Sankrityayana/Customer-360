// A minimal document.cookie so the tests run without jsdom, which needs Node 22.
export function installCookieStub(): void {
  let cookie = "";
  Object.defineProperty(globalThis, "document", {
    configurable: true,
    value: {
      get cookie() {
        return cookie;
      },
      set cookie(value: string) {
        // Setting an empty value with a past expiry removes it, as a browser would.
        cookie = value.includes("expires=Thu, 01 Jan 1970") ? "" : value.split(";")[0];
      },
    },
  });
}

export function setCookie(value: string): void {
  (globalThis.document as { cookie: string }).cookie = value;
}

export function clearCookie(): void {
  (globalThis.document as { cookie: string }).cookie =
    "csrf_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT";
}
