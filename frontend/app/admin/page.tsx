"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { Card, CardHeader } from "@/components/ui/Card";
import { DateText } from "@/components/ui/DateText";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { ApiError } from "@/lib/api";
import { listUsers, ROLES, type AdminUserPage } from "@/lib/admin";
import { patch } from "@/lib/session";

export default function AdminPage() {
  const [page, setPage] = useState<AdminUserPage | null>(null);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    listUsers(search)
      .then((data) => {
        setPage(data);
        setError("");
      })
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load the users"),
      );
  }, [search]);

  useEffect(load, [load]);

  async function act(path: string, body: unknown) {
    setBusy(true);
    setError("");
    try {
      await patch(path, body);
      load();
    } catch (caught) {
      // The API refuses self-changes and no-op changes with a reason; show it rather than a
      // generic failure.
      setError(caught instanceof ApiError ? caught.message : "That change did not go through");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold text-slate-900">Users</h1>
        <Link className="text-sm font-medium text-indigo-600 hover:text-indigo-700" href="/admin/audit">
          Audit log
        </Link>
      </div>

      {error ? (
        <p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </p>
      ) : null}

      <input
        type="search"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
        placeholder="Search by email"
        className="w-full max-w-sm rounded-lg border border-slate-300 px-3 py-2 text-sm"
      />

      <Card>
        <CardHeader title={`${page?.total ?? 0} accounts`} />
        {!page ? (
          <SkeletonRows rows={4} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs tracking-wide text-slate-500 uppercase">
                <tr>
                  <th className="px-5 py-3">Email</th>
                  <th className="px-5 py-3">Role</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Joined</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {page.items.map((user) => (
                  <tr key={user.id} className="border-t border-slate-100 hover:bg-slate-50">
                    <td className="px-5 py-3 font-medium text-slate-900">{user.email}</td>
                    <td className="px-5 py-3">
                      <select
                        value={user.role}
                        disabled={busy}
                        aria-label={`Role for ${user.email}`}
                        onChange={(event) =>
                          act(`/admin/users/${user.id}/role`, { role: event.target.value })
                        }
                        className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm"
                      >
                        {ROLES.map((role) => (
                          <option key={role} value={role}>
                            {role}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="px-5 py-3">
                      {user.is_active ? (
                        <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs text-emerald-700">
                          Active
                        </span>
                      ) : (
                        <span className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs text-slate-600">
                          Deactivated
                        </span>
                      )}
                    </td>
                    <td className="px-5 py-3 text-slate-500">
                      <DateText iso={user.created_at} />
                    </td>
                    <td className="px-5 py-3 text-right">
                      <button
                        disabled={busy}
                        onClick={() => act(`/admin/users/${user.id}/active`, { is_active: !user.is_active })}
                        className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-50"
                      >
                        {user.is_active ? "Deactivate" : "Reactivate"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
