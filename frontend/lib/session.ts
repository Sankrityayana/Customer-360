import { api } from "@/lib/api";

export type Session = { id: string; email: string; role: string; is_active: boolean };

export async function currentSession(): Promise<Session | null> {
  try {
    return await api<Session>("/auth/me");
  } catch {
    return null;
  }
}

export function csrfToken(): string {
  // The server sets this cookie readable on purpose: the header proves the request came from
  // our own script, which is the whole point of a double-submit token.
  const match = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

export async function post<T>(path: string, body: unknown): Promise<T> {
  return api<T>(path, {
    method: "POST",
    body: JSON.stringify(body),
    headers: { "X-CSRF-Token": csrfToken() },
  });
}
