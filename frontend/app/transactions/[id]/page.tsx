"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError } from "@/lib/api";
import { getTransaction, type Transaction } from "@/lib/customers";

export default function TransactionDetailPage() {
  const params = useParams<{ id: string }>();
  const [row, setRow] = useState<Transaction | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!params?.id) return;
    getTransaction(params.id)
      .then(setRow)
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load this transaction"),
      );
  }, [params?.id]);

  if (error) return <p className="p-8 text-sm text-red-400">{error}</p>;
  if (!row) return <p className="p-8 text-sm text-neutral-500">Loading…</p>;

  return (
    <main className="mx-auto flex max-w-md flex-col gap-4 p-8">
      <Link className="text-sm underline" href="/transactions">
        Back to transactions
      </Link>
      <h1 className="text-2xl font-semibold">{row.merchant_name}</h1>
      <dl className="flex flex-col gap-2 text-sm">
        <div className="flex justify-between border-b border-neutral-800 py-1">
          <dt className="text-neutral-500">Amount</dt>
          <dd>
            {row.currency} {row.amount}
          </dd>
        </div>
        <div className="flex justify-between border-b border-neutral-800 py-1">
          <dt className="text-neutral-500">Date</dt>
          <dd>{row.transaction_date.slice(0, 10)}</dd>
        </div>
        <div className="flex justify-between border-b border-neutral-800 py-1">
          <dt className="text-neutral-500">Status</dt>
          <dd>{row.status}</dd>
        </div>
        <div className="flex justify-between py-1">
          <dt className="text-neutral-500">Reference</dt>
          <dd>{row.transaction_reference}</dd>
        </div>
      </dl>
    </main>
  );
}
