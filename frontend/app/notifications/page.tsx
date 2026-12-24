"use client";

import { useCallback, useEffect, useState } from "react";

import { Card, CardHeader } from "@/components/ui/Card";
import { DateTimeText } from "@/components/ui/DateText";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { ApiError } from "@/lib/api";
import { listNotifications, markAllRead, markRead, type NotificationPage } from "@/lib/notifications";

export default function NotificationsPage() {
  const [page, setPage] = useState<NotificationPage | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    listNotifications()
      .then((data) => {
        setPage(data);
        setError("");
      })
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load notifications"),
      );
  }, []);

  useEffect(load, [load]);

  async function act(run: () => Promise<unknown>) {
    setBusy(true);
    try {
      await run();
      load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "That did not go through");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold text-slate-900">Notifications</h1>
        {page && page.unread > 0 ? (
          <button
            disabled={busy}
            onClick={() => act(markAllRead)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-50"
          >
            Mark all read
          </button>
        ) : null}
      </div>

      {error ? (
        <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </p>
      ) : null}

      <Card>
        <CardHeader title={`${page?.unread ?? 0} unread of ${page?.total ?? 0}`} />
        {!page ? (
          <SkeletonRows rows={4} />
        ) : page.items.length === 0 ? (
          <p className="px-5 py-6 text-sm text-slate-500">Nothing has happened yet.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {page.items.map((row) => (
              <li key={row.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                <span
                  className={
                    row.is_read ? "text-slate-500" : "font-medium text-slate-900"
                  }
                >
                  {row.title}
                </span>
                <span className="text-slate-600">{row.message}</span>
                <span className="ml-auto text-xs text-slate-500">
                  <DateTimeText iso={row.created_at} />
                </span>
                {row.is_read ? null : (
                  <button
                    disabled={busy}
                    onClick={() => act(() => markRead(row.id))}
                    className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs hover:bg-slate-50 disabled:opacity-50"
                  >
                    Mark read
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
