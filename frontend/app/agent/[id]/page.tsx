"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { Card, CardHeader } from "@/components/ui/Card";
import { DateTimeText } from "@/components/ui/DateText";
import { INPUT_CLASS, LABEL_CLASS } from "@/components/ui/Input";
import { SkeletonBlock } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ApiError } from "@/lib/api";
import { getAgentCase, type AgentDetail } from "@/lib/agent";
import { humanise } from "@/lib/format";
import { ensureCsrf } from "@/lib/session";
import { Attachments } from "@/components/Attachments";

const NEXT_STATUSES: Record<string, string[]> = {
  SUBMITTED: ["ASSIGNED", "ESCALATED", "REJECTED", "CLOSED"],
  ASSIGNED: ["UNDER_REVIEW", "AWAITING_CUSTOMER", "ESCALATED", "CLOSED"],
  UNDER_REVIEW: ["AWAITING_CUSTOMER", "RESOLVED", "REJECTED", "ESCALATED"],
  AWAITING_CUSTOMER: ["UNDER_REVIEW", "ESCALATED", "CLOSED"],
  ESCALATED: ["UNDER_REVIEW", "RESOLVED", "REJECTED"],
  RESOLVED: ["CLOSED", "UNDER_REVIEW"],
  REJECTED: ["CLOSED"],
  CLOSED: [],
};

export default function AgentCasePage() {
  const params = useParams<{ id: string }>();
  const caseId = params?.id;
  const [detail, setDetail] = useState<AgentDetail | null>(null);
  const [body, setBody] = useState("");
  const [internal, setInternal] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    if (!caseId) return;
    getAgentCase(caseId)
      .then((data) => {
        setDetail(data);
        setError("");
      })
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load this case"),
      );
  }, [caseId]);

  useEffect(load, [load]);

  async function send(path: string, method: string, payload?: unknown) {
    if (!caseId) return;
    setBusy(true);
    setError("");
    try {
      const token = await ensureCsrf();
      const response = await fetch(`/api/v1/agent/cases/${caseId}${path}`, {
        method,
        credentials: "include",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
        body: payload ? JSON.stringify(payload) : undefined,
      });
      const result = await response.json();
      if (!result.success) throw new Error(result.error.message);
      load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "That did not work");
    } finally {
      setBusy(false);
    }
  }

  if (error && !detail) {
    return (
      <p role="alert" className="text-sm text-rose-600">
        {error}
      </p>
    );
  }
  if (!detail) return <SkeletonBlock className="h-40" />;

  const row = detail.case;
  const options = NEXT_STATUSES[row.status] ?? [];

  return (
    <div className="flex flex-col gap-6">
      <Link className="text-sm font-medium text-indigo-600 hover:text-indigo-700" href="/agent">
        Back to the queue
      </Link>

      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold text-slate-900">{row.case_reference}</h1>
        <StatusBadge status={row.status} />
      </div>

      {error ? (
        <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </p>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Case" />
          <dl className="flex flex-col gap-2 p-5 text-sm">
            <div className="flex justify-between border-b border-slate-100 py-1.5">
              <dt className="text-slate-500">Type</dt>
              <dd>{humanise(row.case_type)}</dd>
            </div>
            <div className="flex justify-between border-b border-slate-100 py-1.5">
              <dt className="text-slate-500">Category</dt>
              <dd>{humanise(row.category)}</dd>
            </div>
            <div className="flex justify-between py-1.5">
              <dt className="text-slate-500">Raised</dt>
              <dd>
                <DateTimeText iso={row.created_at} />
              </dd>
            </div>
          </dl>
        </Card>

        <Card>
          <CardHeader title="Move this case" />
          <div className="flex flex-wrap gap-2 p-5">
            {options.length === 0 ? (
              <p className="text-sm text-slate-500">This case is closed and cannot change.</p>
            ) : (
              options.map((status) => (
                <button
                  key={status}
                  disabled={busy}
                  onClick={() => send("/status", "PATCH", { status })}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-50"
                >
                  {humanise(status)}
                </button>
              ))
            )}
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader title="Notes and messages" />
        <ul className="divide-y divide-slate-100">
          {detail.messages.length === 0 ? (
            <li className="px-5 py-6 text-sm text-slate-500">Nothing written yet.</li>
          ) : null}
          {detail.messages.map((message) => (
            <li key={message.id} className="px-5 py-3 text-sm">
              <div className="flex items-center gap-2">
                <span
                  className={
                    message.is_internal
                      ? "rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs text-amber-700"
                      : "rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs text-emerald-700"
                  }
                >
                  {message.is_internal ? "Internal" : "Customer can see"}
                </span>
                <span className="text-xs text-slate-500">
                  <DateTimeText iso={message.created_at} />
                </span>
              </div>
              <p className="mt-1 text-slate-800">{message.body}</p>
            </li>
          ))}
        </ul>

        <form
          onSubmit={(event) => {
            event.preventDefault();
            send("/messages", "POST", { body, is_internal: internal });
            setBody("");
          }}
          className="flex flex-col gap-3 border-t border-slate-200 p-5"
        >
          <label className={LABEL_CLASS}>
            Add a note
            <textarea
              required
              rows={3}
              value={body}
              onChange={(event) => setBody(event.target.value)}
              className={INPUT_CLASS}
            />
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={internal}
              onChange={(event) => setInternal(event.target.checked)}
            />
            Internal only — the customer will not see this
          </label>
          <button
            type="submit"
            disabled={busy}
            className="self-start rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {busy ? "Saving…" : "Add"}
          </button>
        </form>
      </Card>

      <Card>
        <CardHeader title="History" />
        <ol className="flex flex-col gap-3 p-5 text-sm">
          {detail.history.map((entry, index) => (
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
      </Card>

      <Attachments caseId={row.id} />
    </div>
  );
}
