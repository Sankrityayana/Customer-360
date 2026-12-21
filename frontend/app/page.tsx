"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { currentSession, type Session } from "@/lib/session";

export default function Home() {
  // Client-side on purpose: a server component would have to forward the cookie and use an
  // absolute URL, which is two ways to get this wrong for no benefit.
  const [session, setSession] = useState<Session | null>(null);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    currentSession()
      .then(setSession)
      .finally(() => setChecked(true));
  }, []);

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col justify-center gap-6 p-8">
      <h1 className="text-3xl font-semibold">Customer 360</h1>
      <p className="text-neutral-400">
        Service and dispute management. Synthetic data only.
      </p>

      {!checked ? (
        <p className="text-sm text-neutral-500">Checking session…</p>
      ) : session ? (
        <dl className="rounded border border-neutral-800 p-4 text-sm">
          <dt className="text-neutral-500">Signed in as</dt>
          <dd>
            {session.email} — {session.role}
          </dd>
        </dl>
      ) : (
        <p className="text-sm">
          <Link className="underline" href="/login">Sign in</Link>
          {" · "}
          <Link className="underline" href="/register">Create an account</Link>
        </p>
      )}
    </main>
  );
}
