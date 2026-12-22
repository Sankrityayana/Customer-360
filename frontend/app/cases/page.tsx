"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Card } from "@/components/ui/Card";
import { DateText } from "@/components/ui/DateText";
import { EmptyState } from "@/components/ui/EmptyState";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ApiError } from "@/lib/api";
import { humanise, listCases, type CasePage } from "@/lib/cases";

export default function CasesPage() {
  const [page, setPage] = useState<CasePage | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    listCases()
      .then((data) => {
        setPage(data);
        setError("");
      })
      .catch((caught) => setError(caught instanceof ApiError ? caught.message : "Could not load"));
  }, []);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-slate-900">Your cases</h1>
        <Link className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700" href="/cases/new">
          Raise a case
        </Link>
      </div>

      {error ? (
        <p role="alert" className="text-sm text-rose-600">
          {error}
        </p>
      ) : null}
      {!page && !error ? <SkeletonRows rows={4} /> : null}
      {page && page.items.length === 0 ? (
        <EmptyState
          title="No cases yet"
          hint="If a charge looks wrong, raise a dispute and it will appear here."
          actionHref="/cases/new"
          actionLabel="Raise a case"
        />
      ) : null}

      {page && page.items.length > 0 ? (
        <Card className="overflow-hidden">
        <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
            <tr>
              <th className="px-5 py-3">Reference</th>
              <th>Type</th>
              <th>Category</th>
              <th>Status</th>
              <th>Raised</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {page.items.map((row) => (
              <tr key={row.id} className="border-t border-slate-100 hover:bg-slate-50">
                <td className="px-5 py-3 font-medium text-slate-900">{row.case_reference}</td>
                <td>{humanise(row.case_type)}</td>
                <td>{humanise(row.category)}</td>
                <td>
                  <StatusBadge status={row.status} />
                </td>
                <td>
                  <DateText iso={row.created_at} />
                </td>
                <td>
                  <Link className="font-medium text-indigo-600 hover:text-indigo-700" href={`/cases/${row.id}`}>
                    Open
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
        </Card>
      ) : null}
    </div>
  );
}
