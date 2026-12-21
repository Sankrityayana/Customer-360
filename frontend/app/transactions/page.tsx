"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { ApiError } from "@/lib/api";
import { getTransactions, type TransactionPage } from "@/lib/customers";

const PAGE_SIZE = 10;

export default function TransactionsPage() {
  const [page, setPage] = useState<TransactionPage | null>(null);
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    // The error is cleared when the request settles, not before it starts: a synchronous
    // setState in an effect triggers a second render for no reason.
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
    <main className="mx-auto flex max-w-3xl flex-col gap-6 p-8">
      <h1 className="text-2xl font-semibold">Your transactions</h1>

      <div className="flex gap-3">
        <input
          placeholder="Search merchant or reference"
          value={search}
          onChange={(event) => {
            setOffset(0);
            setSearch(event.target.value);
          }}
          className="flex-1 rounded border border-neutral-700 bg-transparent px-3 py-2 text-sm"
        />
        <select
          value={status}
          onChange={(event) => {
            setOffset(0);
            setStatus(event.target.value);
          }}
          className="rounded border border-neutral-700 bg-transparent px-3 py-2 text-sm"
        >
          <option value="">All statuses</option>
          <option value="POSTED">Posted</option>
          <option value="PENDING">Pending</option>
          <option value="REVERSED">Reversed</option>
        </select>
      </div>

      {error ? <p className="text-sm text-red-400">{error}</p> : null}
      {!page ? <p className="text-sm text-neutral-500">Loading…</p> : null}

      {page && page.items.length === 0 ? (
        <p className="text-sm text-neutral-500">No transactions match those filters.</p>
      ) : null}

      {page && page.items.length > 0 ? (
        <>
          <table className="w-full text-left text-sm">
            <thead className="text-neutral-500">
              <tr>
                <th className="py-2">Date</th>
                <th>Merchant</th>
                <th>Amount</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {page.items.map((row) => (
                <tr key={row.id} className="border-t border-neutral-800">
                  <td className="py-2">{row.transaction_date.slice(0, 10)}</td>
                  <td>{row.merchant_name}</td>
                  <td>
                    {row.currency} {row.amount}
                  </td>
                  <td>{row.status}</td>
                  <td>
                    <Link className="underline" href={`/transactions/${row.id}`}>
                      View
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="flex items-center justify-between text-sm text-neutral-400">
            <span>
              {offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} of {page.total}
            </span>
            <span className="flex gap-3">
              <button
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                className="underline disabled:opacity-40"
              >
                Previous
              </button>
              <button
                disabled={offset + PAGE_SIZE >= page.total}
                onClick={() => setOffset(offset + PAGE_SIZE)}
                className="underline disabled:opacity-40"
              >
                Next
              </button>
            </span>
          </div>
        </>
      ) : null}
    </main>
  );
}
