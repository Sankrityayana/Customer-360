import { api } from "@/lib/api";
import { post } from "@/lib/session";

export type TeamCase = {
  id: string;
  case_reference: string;
  case_type: string;
  category: string;
  status: string;
  priority: string;
  assigned_agent_id: string | null;
  assigned_agent_email: string | null;
  created_at: string;
};

export type TeamCasePage = { items: TeamCase[]; total: number; limit: number; offset: number };
export type AssignableAgent = { id: string; email: string; role: string };

export function listTeamCases(params: { status?: string; unassigned?: boolean } = {}) {
  const query = new URLSearchParams({ limit: "20", offset: "0" });
  if (params.status) query.set("status", params.status);
  if (params.unassigned) query.set("unassigned", "true");
  return api<TeamCasePage>(`/supervisor/cases?${query.toString()}`);
}

export function listAssignableAgents() {
  return api<AssignableAgent[]>("/supervisor/agents");
}

export function assignCase(caseId: string, agentId: string) {
  // post(), not api(): a write needs the CSRF header the session helpers add.
  return post<TeamCase>(`/supervisor/cases/${caseId}/assign`, { agent_id: agentId });
}

export function escalateCase(caseId: string, reason: string) {
  return post<TeamCase>(`/supervisor/cases/${caseId}/escalate`, { reason });
}

export function decideResolution(caseId: string, approve: boolean) {
  return post<TeamCase>(`/supervisor/cases/${caseId}/resolution`, { approve });
}
