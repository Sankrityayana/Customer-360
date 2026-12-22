"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError } from "@/lib/api";
import { DateText } from "@/components/ui/DateText";
import { SkeletonBlock } from "@/components/ui/Skeleton";
import { Money } from "@/components/ui/Money";
import { StatusBadge } from "@/components/ui/StatusBadge";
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

  if (error) return <p role="alert" className="text-sm text-rose-600">{error}</p>;
  if (!row) return <SkeletonBlock className="h-40" />;

  return (
    <div className="mx-auto flex w-full max-w-lg flex-col gap-4">
      <Link className="text-sm font-medium text-indigo-600 hover:text-indigo-700" href="/transactions">
        Back to transactions
      </Link>
      <h1 className="text-2xl font-semibold text-slate-900">{row.merchant_name}</h1>
      <dl className="flex flex-col gap-2 rounded-xl border border-slate-200 bg-white p-5 text-sm shadow-sm">
        <div className="flex justify-between border-b border-slate-100 py-1.5">
          <dt className="text-slate-500">Amount</dt>
          <dd>
            <Money amount={row.amount} currency={row.currency} />
          </dd>
        </div>
        <div className="flex justify-between border-b border-slate-100 py-1.5">
          <dt className="text-slate-500">Date</dt>
          <dd>
            <DateText iso={row.transaction_date} />
          </dd>
        </div>
        <div className="flex justify-between border-b border-slate-100 py-1.5">
          <dt className="text-slate-500">Status</dt>
          <dd>
            <StatusBadge status={row.status} />
          </dd>
        </div>
        <div className="flex justify-between py-1">
          <dt className="text-slate-500">Reference</dt>
          <dd>{row.transaction_reference}</dd>
        </div>
      </dl>
    </div>
  );
}
