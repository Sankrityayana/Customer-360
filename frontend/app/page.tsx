"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { SkeletonBlock } from "@/components/ui/Skeleton";
import { currentSession, type Session } from "@/lib/session";

export default function Home() {
  const [session, setSession] = useState<Session | null>(null);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    currentSession()
      .then(setSession)
      .finally(() => setChecked(true));
  }, []);

  if (!checked) return <SkeletonBlock className="h-32" />;

  if (!session) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-3xl font-semibold">Customer 360</h1>
        <p className="text-neutral-400">Service and dispute management. Synthetic data only.</p>
        <p className="text-sm">
          <Link className="underline" href="/login">
            Sign in
          </Link>
          {" · "}
          <Link className="underline" href="/register">
            Create an account
          </Link>
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-3xl font-semibold">Welcome back</h1>
        <p className="text-sm text-neutral-400">
          {session.email} — {session.role}
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <Link
          href="/transactions"
          className="rounded border border-neutral-800 p-4 hover:border-neutral-600"
        >
          <p className="font-medium">Transactions</p>
          <p className="text-sm text-neutral-400">Search and filter your card activity.</p>
        </Link>
        <Link
          href="/cases"
          className="rounded border border-neutral-800 p-4 hover:border-neutral-600"
        >
          <p className="font-medium">Cases</p>
          <p className="text-sm text-neutral-400">Disputes and service requests you have raised.</p>
        </Link>
      </div>
    </div>
  );
}
