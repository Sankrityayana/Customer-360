export type Envelope<T> = {
  success: boolean;
  data: T | null;
  message: string;
  error?: { code: string; message: string; field?: string | null };
};

// A library must not navigate; it reports that the session is gone and the shell decides.
type Listener = () => void;
let sessionExpired: Listener | null = null;

export function onSessionExpired(listener: Listener | null): void {
  sessionExpired = listener;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly field?: string | null,
  ) {
    super(message);
  }
}

function csrfFromCookie(): string {
  const match = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

// One refresh at a time: several panels load in parallel, and three simultaneous refreshes
// would rotate the token three times and invalidate each other.
let inFlight: Promise<boolean> | null = null;

async function refreshSession(): Promise<boolean> {
  if (!inFlight) {
    inFlight = (async () => {
      try {
        // A missing csrf cookie would make the refresh fail with 403 and look like a dead
        // session; fetch one first so only a genuinely dead session logs the user out.
        if (!csrfFromCookie()) {
          await fetch("/api/v1/auth/csrf", { credentials: "include" });
        }
        const response = await fetch("/api/v1/auth/refresh", {
          method: "POST",
          credentials: "include",
          headers: { "X-CSRF-Token": csrfFromCookie() },
        });
        return response.ok;
      } catch {
        return false;
      }
    })().finally(() => {
      inFlight = null;
    });
  }
  return inFlight;
}

export async function api<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  // credentials: "include" is what makes the httpOnly cookie travel; without it every
  // authenticated request would look anonymous.
  const response = await fetch(`/api/v1${path}`, {
    ...init,
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(init.headers ?? {}) },
  });

  const body = (await response.json()) as Envelope<T>;

  // The access token lasts 15 minutes. Without this the app goes quietly dead mid-session:
  // every panel 401s and nothing tells the user why.
  if (response.status === 401 && retry && !path.startsWith("/auth/")) {
    if (await refreshSession()) {
      return api<T>(path, init, false);
    }
    // The refresh token is gone as well — expired, revoked by a logout elsewhere, or cleared
    // by a password reset. That is a signed-out state, not an empty one, so say so.
    sessionExpired?.();
  }

  if (!response.ok || !body.success) {
    throw new ApiError(
      response.status,
      body.error?.code ?? "UNKNOWN",
      body.error?.message ?? "Request failed",
      body.error?.field,
    );
  }

  return body.data as T;
}
