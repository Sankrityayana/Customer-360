"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError } from "@/lib/api";
import { DateTimeText } from "@/components/ui/DateText";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { getCase, getHistory, humanise, type CaseRow, type HistoryRow } from "@/lib/cases";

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

  if (error) return <p className="p-8 text-sm text-red-400">{error}</p>;
  if (!row) return <p className="p-8 text-sm text-neutral-500">Loading…</p>;

  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <Link className="text-sm underline" href="/cases">
        Back to cases
      </Link>
      <div>
        <h1 className="text-2xl font-semibold">{row.case_reference}</h1>
        <p className="text-sm text-neutral-400">
          {humanise(row.case_type)} · {humanise(row.category)}
        </p>
      </div>

      <dl className="flex flex-col gap-2 text-sm">
        <div className="flex justify-between border-b border-neutral-800 py-1">
          <dt className="text-neutral-500">Status</dt>
          <dd>
            <StatusBadge status={row.status} />
          </dd>
        </div>
        <div className="flex justify-between border-b border-neutral-800 py-1">
          <dt className="text-neutral-500">Priority</dt>
          <dd>{humanise(row.priority)}</dd>
        </div>
        <div className="flex justify-between py-1">
          <dt className="text-neutral-500">Raised</dt>
          <dd>
            <DateTimeText iso={row.created_at} />
          </dd>
        </div>
      </dl>

      <p className="text-sm text-neutral-300">{row.description}</p>

      <section className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold">History</h2>
        <ol className="flex flex-col gap-2 text-sm">
          {history.map((entry, index) => (
            <li key={index} className="border-l border-neutral-700 pl-3">
              <span className="text-neutral-400">
                <DateTimeText iso={entry.created_at} />
              </span>
              {" — "}
              {humanise(entry.action)}
              {entry.new_status ? ` → ${humanise(entry.new_status)}` : ""}
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
