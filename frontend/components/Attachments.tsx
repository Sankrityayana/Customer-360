"use client";

import { useCallback, useEffect, useState } from "react";

import { Card, CardHeader } from "@/components/ui/Card";
import { DateTimeText } from "@/components/ui/DateText";
import { api, ApiError } from "@/lib/api";
import { csrfToken, ensureCsrf } from "@/lib/session";

type Attachment = {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  created_at: string;
};

function size(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function Attachments({ caseId }: { caseId: string }) {
  const [rows, setRows] = useState<Attachment[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api<Attachment[]>(`/cases/${caseId}/attachments`)
      .then((data) => {
        setRows(data);
        setError("");
      })
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load the attachments"),
      );
  }, [caseId]);

  useEffect(load, [load]);

  async function upload(file: File) {
    setBusy(true);
    setError("");
    try {
      // A multipart body sets its own boundary, so this one call cannot go through api():
      // it would stamp Content-Type: application/json on it.
      await ensureCsrf();
      const form = new FormData();
      form.append("file", file);
      const response = await fetch(`/api/v1/cases/${caseId}/attachments`, {
        method: "POST",
        credentials: "include",
        headers: { "X-CSRF-Token": csrfToken() },
        body: form,
      });
      const body = await response.json();
      if (!response.ok || !body.success) {
        throw new ApiError(
          response.status,
          body.error?.code ?? "UNKNOWN",
          body.error?.message ?? "Upload failed",
        );
      }
      load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader title="Attachments" />
      <div className="flex flex-col gap-3 px-5 py-4">
        {error ? (
          <p role="alert" className="text-sm text-rose-600">
            {error}
          </p>
        ) : null}
        {!rows ? null : rows.length === 0 ? (
          <p className="text-sm text-slate-500">No attachments yet.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {rows.map((row) => (
              <li key={row.id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
                <a
                  className="font-medium text-indigo-600 hover:text-indigo-700"
                  href={`/api/v1/attachments/${row.id}/download`}
                >
                  {row.filename}
                </a>
                <span className="text-slate-500">{size(row.size_bytes)}</span>
                <span className="ml-auto text-xs text-slate-500">
                  <DateTimeText iso={row.created_at} />
                </span>
              </li>
            ))}
          </ul>
        )}
        <label className="text-sm text-slate-600">
          Add a file (PDF, PNG, JPEG, TXT or CSV, up to 5 MB)
          <input
            type="file"
            disabled={busy}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) upload(file);
              event.target.value = "";
            }}
            className="mt-1 block text-sm"
          />
        </label>
      </div>
    </Card>
  );
}
