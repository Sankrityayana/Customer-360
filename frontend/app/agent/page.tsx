"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Card } from "@/components/ui/Card";
import { DateText } from "@/components/ui/DateText";
import { EmptyState } from "@/components/ui/EmptyState";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ApiError } from "@/lib/api";
import { getMyCases, getQueue, type AgentCasePage } from "@/lib/agent";
import { humanise } from "@/lib/format";
import { ensureCsrf } from "@/lib/session";

export default function AgentQueuePage() {
  const [queue, setQueue] = useState<AgentCasePage | null>(null);
  const [mine, setMine] = useState<AgentCasePage | null>(null);
  const [error, setError] = useState("");

  function load() {
    Promise.all([getQueue(), getMyCases()])
      .then(([queuePage, minePage]) => {
        setQueue(queuePage);
        setMine(minePage);
        setError("");
      })
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load the queue"),
      );
  }

  useEffect(load, []);

  async function claim(caseId: string) {
    const token = await ensureCsrf();
    const response = await fetch(`/api/v1/agent/cases/${caseId}/claim`, {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRF-Token": token },
    });
    if (!response.ok) {
      // 409 means another agent was faster; reloading shows the truth rather than guessing.
      setError("Another agent took that case. The queue has been refreshed.");
    }
    load();
  }

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold text-slate-900">Agent workspace</h1>

      {error ? (
        <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </p>
      ) : null}

      <Card>
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">Unclaimed queue</h2>
          <span className="text-xs text-slate-500">{queue?.total ?? 0} waiting</span>
        </div>
        {!queue && !error ? <SkeletonRows rows={3} /> : null}
        {queue && queue.items.length === 0 ? (
          <EmptyState
            title="Nothing waiting"
            hint="Cases appear here as soon as a customer raises a dispute."
          />
        ) : null}
        {queue && queue.items.length > 0 ? (
          <ul className="divide-y divide-slate-100">
            {queue.items.map((row) => (
              <li key={row.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                <Link className="font-medium text-slate-900 hover:underline" href={`/agent/${row.id}`}>
                  {row.case_reference}
                </Link>
                <StatusBadge status={row.status} />
                <span className="text-slate-500">{humanise(row.category)}</span>
                <span className="ml-auto text-slate-500">
                  <DateText iso={row.created_at} />
                </span>
                <button
                  onClick={() => claim(row.id)}
                  className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
                >
                  Claim
                </button>
              </li>
            ))}
          </ul>
        ) : null}
      </Card>

      <Card>
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
          <h2 className="text-sm font-semibold text-slate-900">My cases</h2>
          <span className="text-xs text-slate-500">{mine?.total ?? 0} assigned</span>
        </div>
        {!mine && !error ? <SkeletonRows rows={3} /> : null}
        {mine && mine.items.length === 0 ? (
          <EmptyState
            title="No cases assigned"
            hint="Claim one from the queue and it will appear here."
          />
        ) : null}
        {mine && mine.items.length > 0 ? (
          <ul className="divide-y divide-slate-100">
            {mine.items.map((row) => (
              <li key={row.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                <Link className="font-medium text-slate-900 hover:underline" href={`/agent/${row.id}`}>
                  {row.case_reference}
                </Link>
                <StatusBadge status={row.status} />
                <span className="ml-auto text-slate-500">{humanise(row.category)}</span>
              </li>
            ))}
          </ul>
        ) : null}
      </Card>
    </div>
  );
}
