"use client";

import { useEffect, useState } from "react";

import { Card, CardHeader } from "@/components/ui/Card";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { ApiError } from "@/lib/api";
import { getSummary, type Summary } from "@/lib/analytics";
import { humanise } from "@/lib/format";

function hours(value: number | null): string {
  // Null means nothing has been resolved; showing 0 would claim instant service.
  if (value === null) return "—";
  return value < 24 ? `${value.toFixed(1)} h` : `${(value / 24).toFixed(1)} d`;
}

export default function AnalyticsPage() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getSummary()
      .then(setSummary)
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load the numbers"),
      );
  }, []);

  if (error) {
    return (
      <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
        {error}
      </p>
    );
  }

  if (!summary) return <SkeletonRows rows={5} />;

  const busiest = Math.max(1, ...summary.by_status.map((row) => row.count));
  const peakDay = Math.max(1, ...summary.volume.map((day) => day.created));

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold text-slate-900">Analytics</h1>

      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardHeader title="Resolved cases" />
          <p className="px-5 py-4 text-2xl font-semibold text-slate-900">{summary.resolution.count}</p>
        </Card>
        <Card>
          <CardHeader title="Median resolution" />
          <p className="px-5 py-4 text-2xl font-semibold text-slate-900">
            {hours(summary.resolution.median_hours)}
          </p>
        </Card>
        <Card>
          <CardHeader title="90th percentile" />
          <p className="px-5 py-4 text-2xl font-semibold text-slate-900">
            {hours(summary.resolution.p90_hours)}
          </p>
        </Card>
      </div>

      <Card>
        <CardHeader title="Cases by status" />
        <ul className="flex flex-col gap-3 px-5 py-4">
          {summary.by_status.map((row) => (
            <li key={row.status} className="flex items-center gap-3 text-sm">
              <span className="w-44 shrink-0 text-slate-600">{humanise(row.status)}</span>
              <span className="h-2 flex-1 rounded-full bg-slate-100">
                <span
                  className="block h-2 rounded-full bg-indigo-500"
                  style={{ width: `${(row.count / busiest) * 100}%` }}
                />
              </span>
              <span className="w-8 text-right font-medium text-slate-900">{row.count}</span>
            </li>
          ))}
        </ul>
      </Card>

      <Card>
        <CardHeader title="By agent" />
        {summary.by_agent.length === 0 ? (
          <p className="px-5 py-6 text-sm text-slate-500">No cases are assigned yet.</p>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="text-xs tracking-wide text-slate-500 uppercase">
              <tr>
                <th className="px-5 py-3">Agent</th>
                <th className="px-5 py-3">Open</th>
                <th className="px-5 py-3">Resolved</th>
              </tr>
            </thead>
            <tbody>
              {summary.by_agent.map((row) => (
                <tr key={row.agent_id} className="border-t border-slate-100">
                  <td className="px-5 py-3 font-medium text-slate-900">{row.email}</td>
                  <td className="px-5 py-3">{row.open}</td>
                  <td className="px-5 py-3">{row.resolved}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <Card>
        <CardHeader title="New cases, last 14 days (UTC)" />
        <div className="flex h-32 items-end gap-1 px-5 py-4">
          {summary.volume.map((day) => (
            <div
              key={day.date}
              title={`${day.date}: ${day.created} created, ${day.closed} closed`}
              className="flex-1 rounded-t bg-indigo-400"
              style={{ height: `${Math.max(2, (day.created / peakDay) * 100)}%` }}
            />
          ))}
        </div>
      </Card>
    </div>
  );
}
