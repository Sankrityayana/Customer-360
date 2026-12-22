import { api } from "@/lib/api";

export type AgentCase = {
  id: string;
  case_reference: string;
  case_type: string;
  category: string;
  status: string;
  priority: string;
  assigned_to_me: boolean;
  created_at: string;
};

export type AgentCasePage = { items: AgentCase[]; total: number; limit: number; offset: number };

export type AgentMessage = {
  id: string;
  body: string;
  is_internal: boolean;
  kind: string;
  created_at: string;
};

export type AgentDetail = {
  case: AgentCase;
  history: { action: string; old_status: string | null; new_status: string | null; created_at: string }[];
  messages: AgentMessage[];
};

export async function getQueue(limit = 20, offset = 0): Promise<AgentCasePage> {
  return api<AgentCasePage>(`/agent/queue?limit=${limit}&offset=${offset}`);
}

export async function getMyCases(limit = 20, offset = 0): Promise<AgentCasePage> {
  return api<AgentCasePage>(`/agent/cases?limit=${limit}&offset=${offset}`);
}

export async function getAgentCase(id: string): Promise<AgentDetail> {
  return api<AgentDetail>(`/agent/cases/${id}`);
}
