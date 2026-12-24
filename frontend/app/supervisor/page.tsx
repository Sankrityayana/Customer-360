"use client";

import { useCallback, useEffect, useState } from "react";

import { Card, CardHeader } from "@/components/ui/Card";
import { DateText } from "@/components/ui/DateText";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ApiError } from "@/lib/api";
import {
  assignCase,
  decideResolution,
  escalateCase,
  listAssignableAgents,
  listTeamCases,
  type AssignableAgent,
  type TeamCasePage,
} from "@/lib/supervisor";

export default function SupervisorPage() {
  const [page, setPage] = useState<TeamCasePage | null>(null);
  const [agents, setAgents] = useState<AssignableAgent[]>([]);
  const [unassigned, setUnassigned] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    Promise.all([listTeamCases({ unassigned }), listAssignableAgents()])
      .then(([cases, people]) => {
        setPage(cases);
        setAgents(people);
        setError("");
      })
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Could not load the cases"),
      );
  }, [unassigned]);

  useEffect(load, [load]);

  async function act(run: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await run();
      load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "That change did not go through");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold text-slate-900">Supervisor</h1>

      {error ? (
        <p
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700"
        >
          {error}
        </p>
      ) : null}

      <label className="flex items-center gap-2 text-sm text-slate-600">
        <input
          type="checkbox"
          checked={unassigned}
          onChange={(event) => setUnassigned(event.target.checked)}
        />
        Unassigned only
      </label>

      <Card>
        <CardHeader title={`${page?.total ?? 0} cases`} />
        {!page ? (
          <SkeletonRows rows={4} />
        ) : page.items.length === 0 ? (
          <p className="px-5 py-6 text-sm text-slate-500">No cases match that filter.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs tracking-wide text-slate-500 uppercase">
                <tr>
                  <th className="px-5 py-3">Case</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Agent</th>
                  <th className="px-5 py-3">Opened</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {page.items.map((row) => (
                  <tr key={row.id} className="border-t border-slate-100 hover:bg-slate-50">
                    <td className="px-5 py-3 font-medium text-slate-900">{row.case_reference}</td>
                    <td className="px-5 py-3">
                      <StatusBadge status={row.status} />
                    </td>
                    <td className="px-5 py-3">
                      <select
                        value={row.assigned_agent_id ?? ""}
                        disabled={busy || row.status === "CLOSED"}
                        aria-label={`Assign ${row.case_reference}`}
                        onChange={(event) => {
                          const agentId = event.target.value;
                          if (agentId) act(() => assignCase(row.id, agentId));
                        }}
                        className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm disabled:opacity-50"
                      >
                        <option value="">Unassigned</option>
                        {/* The holder may no longer be assignable — role changed or the account
                            was deactivated. Without their own option the browser falls back to
                            the first one and the case looks unassigned. */}
                        {row.assigned_agent_id &&
                        !agents.some((agent) => agent.id === row.assigned_agent_id) ? (
                          <option key={row.assigned_agent_id} value={row.assigned_agent_id}>
                            {row.assigned_agent_email ?? row.assigned_agent_id} (not assignable)
                          </option>
                        ) : null}
                        {agents.map((agent) => (
                          <option key={agent.id} value={agent.id}>
                            {agent.email}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="px-5 py-3 text-slate-500">
                      <DateText iso={row.created_at} />
                    </td>
                    <td className="flex flex-wrap justify-end gap-2 px-5 py-3">
                      {row.status === "RESOLVED" ? (
                        <>
                          <button
                            disabled={busy}
                            onClick={() => act(() => decideResolution(row.id, true))}
                            className="rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-sm text-emerald-800 disabled:opacity-50"
                          >
                            Approve
                          </button>
                          <button
                            disabled={busy}
                            onClick={() => act(() => decideResolution(row.id, false))}
                            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm disabled:opacity-50"
                          >
                            Send back
                          </button>
                        </>
                      ) : row.status !== "ESCALATED" && row.status !== "CLOSED" ? (
                        <button
                          disabled={busy}
                          onClick={() => act(() => escalateCase(row.id, ""))}
                          className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-sm text-amber-800 disabled:opacity-50"
                        >
                          Escalate
                        </button>
                      ) : null}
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
