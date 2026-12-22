"use client";

import Link from "next/link";
import { useState } from "react";

import { FieldError } from "@/components/ui/FieldError";
import { INPUT_CLASS, LABEL_CLASS } from "@/components/ui/Input";
import { ApiError } from "@/lib/api";
import { post } from "@/lib/session";

export default function ResetPasswordPage() {
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [step, setStep] = useState<"request" | "confirm" | "done">("request");
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);

  async function requestLink(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const result = await post<{ sent: boolean; reset_token?: string }>(
        "/auth/password-reset/request",
        { email },
      );
      // Outside production the API returns the token because there is no mail provider yet;
      // the page pre-fills it so the flow is usable in development.
      if (result.reset_token) setToken(result.reset_token);
      setStep("confirm");
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught : new ApiError(0, "NETWORK", "Could not reach the server"),
      );
    } finally {
      setBusy(false);
    }
  }

  async function confirmReset(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await post("/auth/password-reset/confirm", { token, password });
      setStep("done");
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught : new ApiError(0, "NETWORK", "Could not reach the server"),
      );
    } finally {
      setBusy(false);
    }
  }

  if (step === "done") {
    return (
      <div className="flex max-w-sm flex-col gap-4">
        <h1 className="text-2xl font-semibold text-slate-900">Password updated</h1>
        <p className="text-sm text-slate-500">You can now sign in with the new password.</p>
        <Link className="text-sm font-medium text-indigo-600 hover:text-indigo-700" href="/login">
          Go to sign in
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto flex w-full max-w-sm flex-col gap-6 py-12">
      <h1 className="text-2xl font-semibold text-slate-900">Reset your password</h1>

      {step === "request" ? (
        <form onSubmit={requestLink} className="flex flex-col gap-4 text-sm">
          <label className={LABEL_CLASS}>
            Email
            <input
              type="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className={INPUT_CLASS}
            />
            <FieldError message={error?.field === "email" ? error.message : undefined} />
          </label>
          <button
            type="submit"
            disabled={busy}
            className="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white transition hover:bg-indigo-700 disabled:opacity-50"
          >
            {busy ? "Sending…" : "Send reset link"}
          </button>
          <FieldError message={error && !error.field ? error.message : undefined} />
        </form>
      ) : (
        <form onSubmit={confirmReset} className="flex flex-col gap-4 text-sm">
          <label className={LABEL_CLASS}>
            Reset token
            <input
              required
              value={token}
              onChange={(event) => setToken(event.target.value)}
              className={`${INPUT_CLASS} font-mono text-xs`}
            />
            <FieldError message={error?.field === "token" ? error.message : undefined} />
          </label>
          <label className={LABEL_CLASS}>
            New password
            <input
              type="password"
              required
              minLength={12}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className={INPUT_CLASS}
            />
            <span className="text-xs font-normal text-slate-500">At least 12 characters.</span>
            <FieldError message={error?.field === "password" ? error.message : undefined} />
          </label>
          <button
            type="submit"
            disabled={busy}
            className="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white transition hover:bg-indigo-700 disabled:opacity-50"
          >
            {busy ? "Updating…" : "Set new password"}
          </button>
          <FieldError message={error && !error.field ? error.message : undefined} />
        </form>
      )}

      <p className="text-sm text-slate-500">
        <Link className="font-medium text-indigo-600 hover:text-indigo-700" href="/login">
          Back to sign in
        </Link>
      </p>
    </div>
  );
}
