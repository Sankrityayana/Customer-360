export type Envelope<T> = {
  success: boolean;
  data: T | null;
  message: string;
  error?: { code: string; message: string; field?: string | null };
};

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

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  // credentials: "include" is what makes the httpOnly cookie travel; without it every
  // authenticated request would look anonymous.
  const response = await fetch(`/api/v1${path}`, {
    ...init,
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(init.headers ?? {}) },
  });

  const body = (await response.json()) as Envelope<T>;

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
