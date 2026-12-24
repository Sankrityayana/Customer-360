import { api } from "@/lib/api";

export type StatusCount = { status: string; count: number };
export type AgentRow = { agent_id: string; email: string; open: number; resolved: number };
export type Resolution = { count: number; median_hours: number | null; p90_hours: number | null };
export type VolumeDay = { date: string; created: number; closed: number };

export type Summary = {
  by_status: StatusCount[];
  by_agent: AgentRow[];
  resolution: Resolution;
  volume: VolumeDay[];
};

export function getSummary() {
  return api<Summary>("/analytics/summary");
}
