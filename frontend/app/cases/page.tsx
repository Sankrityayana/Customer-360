"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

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
    <main className="mx-auto flex max-w-3xl flex-col gap-6 p-8">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Your cases</h1>
        <Link className="text-sm underline" href="/cases/new">
          Raise a case
        </Link>
      </div>

      {error ? <p className="text-sm text-red-400">{error}</p> : null}
      {!page ? <p className="text-sm text-neutral-500">Loading…</p> : null}
      {page && page.items.length === 0 ? (
        <p className="text-sm text-neutral-500">No cases yet.</p>
      ) : null}

      {page && page.items.length > 0 ? (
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
                <td>{humanise(row.status)}</td>
                <td>{row.created_at.slice(0, 10)}</td>
                <td>
                  <Link className="underline" href={`/cases/${row.id}`}>
                    Open
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </main>
  );
}
