"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { FieldError } from "@/components/ui/FieldError";
import { ApiError } from "@/lib/api";
import { post } from "@/lib/session";

export function RegisterForm() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await post("/auth/register", { email, password });
      router.push("/login");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught : new ApiError(0, "UNKNOWN", "Could not register"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <label className="flex flex-col gap-1 text-sm">
        Email
        <input
          type="email"
          required
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          className="rounded border border-neutral-700 bg-transparent px-3 py-2"
        />
        <FieldError message={error?.field === "email" ? error.message : undefined} />
      </label>
      <label className="flex flex-col gap-1 text-sm">
        Password
        <input
          type="password"
          required
          minLength={12}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className="rounded border border-neutral-700 bg-transparent px-3 py-2"
        />
        <span className="text-xs text-neutral-500">At least 12 characters.</span>
        <FieldError message={error?.field === "password" ? error.message : undefined} />
      </label>
      <FieldError message={error && !error.field ? error.message : undefined} />
      <button
        type="submit"
        disabled={busy}
        className="rounded bg-neutral-100 px-3 py-2 text-sm font-medium text-neutral-900 disabled:opacity-50"
      >
        {busy ? "Creating…" : "Create account"}
      </button>
    </form>
  );
}
