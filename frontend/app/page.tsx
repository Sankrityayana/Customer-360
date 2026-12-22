"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Card, CardHeader } from "@/components/ui/Card";
import { Money } from "@/components/ui/Money";
import { SkeletonBlock } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { listCases, type CasePage } from "@/lib/cases";
import { getTransactions, type TransactionPage } from "@/lib/customers";
import { currentSession, type Session } from "@/lib/session";

export default function Home() {
  const [session, setSession] = useState<Session | null>(null);
  const [checked, setChecked] = useState(false);
  const [transactions, setTransactions] = useState<TransactionPage | null>(null);
  const [casePage, setCasePage] = useState<CasePage | null>(null);
  const [loadError, setLoadError] = useState("");
  const isStaff = session ? ["AGENT", "SUPERVISOR", "ADMIN"].includes(session.role) : false;

  useEffect(() => {
    currentSession()
      .then((active) => {
        setSession(active);
        // Staff have no customer profile, so the summary would 404 for them.
        if (!active || ["AGENT", "SUPERVISOR", "ADMIN"].includes(active.role)) return;
        // One catch for both: a failure must not be dressed up as "you have no cases", which
        // is what rendering an empty list after an error would say.
        if (!active || ["AGENT", "SUPERVISOR", "ADMIN"].includes(active.role)) return;
        Promise.all([getTransactions({ limit: 5 }), listCases(5, 0)])
          .then(([transactionPage, casePage]) => {
            setTransactions(transactionPage);
            setCasePage(casePage);
            setLoadError("");
          })
          .catch(() => setLoadError("Could not load your summary. Reload to try again."));
      })
      .catch(() => setLoadError("Could not reach the server. Reload to try again."))
      .finally(() => setChecked(true));
  }, []);

  if (!checked) return <SkeletonBlock className="h-40" />;

  if (!session) {
    return (
      <div className="flex flex-col items-start gap-5 py-10">
        <h1 className="text-4xl font-semibold tracking-tight text-slate-900">
          Service and disputes, in one place
        </h1>
        <p className="max-w-xl text-slate-600">
          Raise a dispute against a card transaction, follow it through to resolution, and see
          every case your account has ever opened.
        </p>
        <div className="flex gap-3">
          <Link
            href="/login"
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Sign in
          </Link>
          <Link
            href="/register"
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
          >
            Create an account
          </Link>
        </div>
      </div>
    );
  }

  // The total comes from the API, not from the five rows on screen: counting a partial page
  // and labelling it "open cases" reports a number that is simply wrong.
  const cases = casePage?.items ?? null;

  if (isStaff) {
    return (
      <div className="flex flex-col gap-4">
        <h1 className="text-2xl font-semibold text-slate-900">Welcome back</h1>
        <p className="text-sm text-slate-500">
          {session.email} · {session.role}
        </p>
        <Link
          href="/agent"
          className="w-fit rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
        >
          Open the agent queue
        </Link>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Welcome back</h1>
        <p className="text-sm text-slate-500">
          {session.email} · {session.role}
        </p>
      </div>

      {loadError ? (
        <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {loadError}
        </p>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-3">
        <Card className="p-5">
          <p className="text-xs font-medium tracking-wide text-slate-500 uppercase">Transactions</p>
          <p className="mt-2 text-3xl font-semibold text-slate-900">
            {transactions?.total ?? "—"}
          </p>
          <Link className="mt-1 inline-block text-sm text-indigo-600 hover:text-indigo-700" href="/transactions">
            View all
          </Link>
        </Card>
        <Card className="p-5">
          <p className="text-xs font-medium tracking-wide text-slate-500 uppercase">Cases</p>
          <p className="mt-2 text-3xl font-semibold text-slate-900">{casePage?.total ?? "—"}</p>
          <Link className="mt-1 inline-block text-sm text-indigo-600 hover:text-indigo-700" href="/cases">
            View cases
          </Link>
        </Card>
        <Card className="p-5">
          <p className="text-xs font-medium tracking-wide text-slate-500 uppercase">Raise a case</p>
          <p className="mt-2 text-sm text-slate-600">Something wrong with a charge?</p>
          <Link className="mt-1 inline-block text-sm text-indigo-600 hover:text-indigo-700" href="/cases/new">
            Start a dispute
          </Link>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="Recent transactions"
            action={
              <Link className="text-sm text-indigo-600 hover:text-indigo-700" href="/transactions">
                All
              </Link>
            }
          />
          {transactions ? (
            <ul className="divide-y divide-slate-100">
              {transactions.items.map((row) => (
                <li key={row.id} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
                  <span className="truncate text-slate-800">{row.merchant_name}</span>
                  <span className="flex items-center gap-3">
                    <StatusBadge status={row.status} />
                    <Money amount={row.amount} currency={row.currency} />
                  </span>
                </li>
              ))}
            </ul>
          ) : loadError ? (
            <p className="px-5 py-8 text-sm text-slate-500">Unavailable right now.</p>
          ) : (
            <SkeletonBlock className="m-5 h-24" />
          )}
        </Card>

        <Card>
          <CardHeader
            title="Recent cases"
            action={
              <Link className="text-sm text-indigo-600 hover:text-indigo-700" href="/cases">
                All
              </Link>
            }
          />
          {cases && cases.length > 0 ? (
            <ul className="divide-y divide-slate-100">
              {cases.map((row) => (
                <li key={row.id} className="flex items-center justify-between gap-3 px-5 py-3 text-sm">
                  <Link className="truncate text-slate-800 hover:underline" href={`/cases/${row.id}`}>
                    {row.case_reference}
                  </Link>
                  <StatusBadge status={row.status} />
                </li>
              ))}
            </ul>
          ) : loadError ? (
            <p className="px-5 py-8 text-sm text-slate-500">Unavailable right now.</p>
          ) : (
            <p className="px-5 py-8 text-sm text-slate-500">
              No cases yet.{" "}
              <Link className="text-indigo-600 hover:text-indigo-700" href="/cases/new">
                Raise one
              </Link>
              .
            </p>
          )}
        </Card>
      </div>
    </div>
  );
}
