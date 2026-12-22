"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Card } from "@/components/ui/Card";
import { DateText } from "@/components/ui/DateText";
import { EmptyState } from "@/components/ui/EmptyState";
import { Money } from "@/components/ui/Money";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ApiError } from "@/lib/api";
import { INPUT_CLASS } from "@/components/ui/Input";
import { getTransactions, type TransactionPage } from "@/lib/customers";

const PAGE_SIZE = 10;

export default function TransactionsPage() {
  const [page, setPage] = useState<TransactionPage | null>(null);
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    getTransactions({ status, search, limit: PAGE_SIZE, offset })
      .then((data) => {
        setPage(data);
        setError("");
      })
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load transactions"),
      );
  }, [status, search, offset]);

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold text-slate-900">Your transactions</h1>

      <div className="flex flex-col gap-3 sm:flex-row">
        <label className="flex-1 text-sm">
          <span className="sr-only">Search merchant or reference</span>
          <input
            placeholder="Search merchant or reference"
            value={search}
            onChange={(event) => {
              setOffset(0);
              setSearch(event.target.value);
            }}
            className={INPUT_CLASS}
          />
        </label>
        <label className="text-sm">
          <span className="sr-only">Status</span>
          <select
            value={status}
            onChange={(event) => {
              setOffset(0);
              setStatus(event.target.value);
            }}
            className={INPUT_CLASS}
          >
            <option value="">All statuses</option>
            <option value="POSTED">Posted</option>
            <option value="PENDING">Pending</option>
            <option value="REVERSED">Reversed</option>
          </select>
        </label>
      </div>

      {error ? (
        <p role="alert" className="text-sm text-rose-600">
          {error}
        </p>
      ) : null}

      {!page && !error ? <SkeletonRows rows={6} /> : null}

      {page && page.items.length === 0 ? (
        <EmptyState
          title="No transactions match those filters"
          hint="Try clearing the search or choosing a different status."
        />
      ) : null}

      {page && page.items.length > 0 ? (
        <Card>
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3">Date</th>
                  <th className="py-3">Merchant</th>
                  <th className="py-3">Amount</th>
                  <th className="py-3">Status</th>
                  <th className="py-3" />
                </tr>
              </thead>
              <tbody>
                {page.items.map((row) => (
                  <tr key={row.id} className="border-t border-slate-100 hover:bg-slate-50">
                    <td className="px-5 py-3">
                      <DateText iso={row.transaction_date} />
                    </td>
                    <td className="py-3 text-slate-800">{row.merchant_name}</td>
                    <td className="py-3">
                      <Money amount={row.amount} currency={row.currency} />
                    </td>
                    <td className="py-3">
                      <StatusBadge status={row.status} />
                    </td>
                    <td className="py-3 pr-5">
                      <Link className="font-medium text-indigo-600 hover:text-indigo-700" href={`/transactions/${row.id}`}>
                        View
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between border-t border-slate-200 px-5 py-3 text-sm text-slate-500">
            <span>
              {offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} of {page.total}
            </span>
            <span className="flex gap-3">
              <button
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                className="font-medium text-indigo-600 hover:text-indigo-700 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                disabled={offset + PAGE_SIZE >= page.total}
                onClick={() => setOffset(offset + PAGE_SIZE)}
                className="font-medium text-indigo-600 hover:text-indigo-700 disabled:opacity-40"
              >
                Next
              </button>
            </span>
          </div>
        </>
        </Card>
      ) : null}
    </div>
  );
}
