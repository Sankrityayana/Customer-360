"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError } from "@/lib/api";
import { DateTimeText } from "@/components/ui/DateText";
import { SkeletonBlock } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { getCase, getHistory, humanise, type CaseRow, type HistoryRow } from "@/lib/cases";
import { Attachments } from "@/components/Attachments";

export default function CaseDetailPage() {
  const params = useParams<{ id: string }>();
  const [row, setRow] = useState<CaseRow | null>(null);
  const [history, setHistory] = useState<HistoryRow[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!params?.id) return;
    Promise.all([getCase(params.id), getHistory(params.id)])
      .then(([detail, trail]) => {
        setRow(detail);
        setHistory(trail);
        setError("");
      })
      .catch((caught) => setError(caught instanceof ApiError ? caught.message : "Could not load"));
  }, [params?.id]);

  if (error) return <p role="alert" className="text-sm text-rose-600">{error}</p>;
  if (!row) return <SkeletonBlock className="h-40" />;

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
      <Link className="text-sm font-medium text-indigo-600 hover:text-indigo-700" href="/cases">
        Back to cases
      </Link>
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">{row.case_reference}</h1>
        <p className="text-sm text-slate-500">
          {humanise(row.case_type)} · {humanise(row.category)}
        </p>
      </div>

      <dl className="flex flex-col gap-2 rounded-xl border border-slate-200 bg-white p-5 text-sm shadow-sm">
        <div className="flex justify-between border-b border-slate-100 py-1.5">
          <dt className="text-slate-500">Status</dt>
          <dd>
            <StatusBadge status={row.status} />
          </dd>
        </div>
        <div className="flex justify-between border-b border-slate-100 py-1.5">
          <dt className="text-slate-500">Priority</dt>
          <dd>{humanise(row.priority)}</dd>
        </div>
        <div className="flex justify-between py-1">
          <dt className="text-slate-500">Raised</dt>
          <dd>
            <DateTimeText iso={row.created_at} />
          </dd>
        </div>
      </dl>

      <p className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-700 shadow-sm">
        {row.description}
      </p>

      <section className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold text-slate-900">History</h2>
        <ol className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-5 text-sm shadow-sm">
          {history.map((entry, index) => (
            <li key={index} className="border-l-2 border-indigo-200 pl-3">
              <span className="text-slate-500">
                <DateTimeText iso={entry.created_at} />
              </span>
              {" — "}
              {humanise(entry.action)}
              {entry.new_status ? ` → ${humanise(entry.new_status)}` : ""}
            </li>
          ))}
        </ol>
      </section>

      <Attachments caseId={row.id} />
    </div>
  );
}
