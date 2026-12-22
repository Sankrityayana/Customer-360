"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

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
        <h1 className="text-2xl font-semibold">Your cases</h1>
        <Link className="text-sm underline" href="/cases/new">
          Raise a case
        </Link>
      </div>

      {error ? (
        <p role="alert" className="text-sm text-red-400">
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
        <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-neutral-500">
            <tr>
              <th className="py-2">Reference</th>
              <th>Type</th>
              <th>Category</th>
              <th>Status</th>
              <th>Raised</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {page.items.map((row) => (
              <tr key={row.id} className="border-t border-neutral-800">
                <td className="py-2">{row.case_reference}</td>
                <td>{humanise(row.case_type)}</td>
                <td>{humanise(row.category)}</td>
                <td>
                  <StatusBadge status={row.status} />
                </td>
                <td>
                  <DateText iso={row.created_at} />
                </td>
                <td>
                  <Link className="underline" href={`/cases/${row.id}`}>
                    Open
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      ) : null}
    </div>
  );
}
