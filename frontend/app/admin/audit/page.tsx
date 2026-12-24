"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Card, CardHeader } from "@/components/ui/Card";
import { DateTimeText } from "@/components/ui/DateText";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { ApiError } from "@/lib/api";
import { listAudit, type AuditPage } from "@/lib/admin";
import { humanise } from "@/lib/format";

export default function AuditPageView() {
  const [page, setPage] = useState<AuditPage | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    listAudit()
      .then(setPage)
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load the audit log"),
      );
  }, []);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold text-slate-900">Audit log</h1>
        <Link className="text-sm font-medium text-indigo-600 hover:text-indigo-700" href="/admin">
          Users
        </Link>
      </div>

      {error ? (
        <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </p>
      ) : null}

      <Card>
        <CardHeader title={`${page?.total ?? 0} recorded changes`} />
        {!page ? (
          <SkeletonRows rows={4} />
        ) : page.items.length === 0 ? (
          <p className="px-5 py-6 text-sm text-slate-500">Nothing has been changed yet.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {page.items.map((row) => (
              <li key={row.id} className="flex flex-wrap items-center gap-2 px-5 py-3 text-sm">
                <span className="font-medium text-slate-900">{humanise(row.action)}</span>
                {row.detail ? <span className="text-slate-500">{row.detail}</span> : null}
                <span className="ml-auto text-xs text-slate-500">
                  <DateTimeText iso={row.created_at} />
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
