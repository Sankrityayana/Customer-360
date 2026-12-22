import { ApiError, api } from "@/lib/api";

export type Session = { id: string; email: string; role: string; is_active: boolean };

export async function currentSession(): Promise<Session | null> {
  try {
    return await api<Session>("/auth/me");
  } catch (caught) {
    // Only an authentication failure means "signed out". A cold start or a 500 is the server
    // being unreachable, and telling a signed-in user to sign in then would be a lie.
    if (caught instanceof ApiError && (caught.status === 401 || caught.status === 403)) {
      return null;
    }
    throw caught;
  }
}

export function csrfToken(): string {
  // The server sets this cookie readable on purpose: the header proves the request came from
  // our own script, which is the whole point of a double-submit token.
  const match = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

export async function ensureCsrf(): Promise<string> {
  const existing = csrfToken();
  if (existing) return existing;
  // A first-time visitor has no cookie yet, so the first write would be refused with an empty
  // header. Ask the server for one before sending anything.
  const response = await fetch("/api/v1/auth/csrf", { credentials: "include" });
  const body = await response.json();
  return body?.data?.csrf_token ?? csrfToken();
}

export async function post<T>(path: string, body: unknown): Promise<T> {
  const token = await ensureCsrf();
  return api<T>(path, {
    method: "POST",
    body: JSON.stringify(body),
    headers: { "X-CSRF-Token": token },
  });
}

export async function patch<T>(path: string, body: unknown): Promise<T> {
  const token = await ensureCsrf();
  return api<T>(path, {
    method: "PATCH",
    body: JSON.stringify(body),
    headers: { "X-CSRF-Token": token },
  });
}
