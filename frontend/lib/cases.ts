import { api } from "@/lib/api";

export type CaseRow = {
  id: string;
  case_reference: string;
  case_type: string;
  category: string;
  status: string;
  priority: string;
  description: string;
  transaction_id: string | null;
  created_at: string;
};

export type CasePage = { items: CaseRow[]; total: number; limit: number; offset: number };

export type HistoryRow = {
  action: string;
  old_status: string | null;
  new_status: string | null;
  created_at: string;
};

export const DISPUTE_CATEGORIES = [
  "UNRECOGNISED_TRANSACTION",
  "DUPLICATE_TRANSACTION",
  "INCORRECT_AMOUNT",
  "SERVICE_NOT_RECEIVED",
  "REFUND_NOT_RECEIVED",
  "OTHER",
];

export const REQUEST_CATEGORIES = [
  "ACCOUNT_INFORMATION",
  "PROFILE_UPDATE",
  "GENERAL_ENQUIRY",
  "TECHNICAL_SUPPORT",
  "COMPLAINT",
  "OTHER",
];

export function humanise(value: string): string {
  return value
    .toLowerCase()
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export async function listCases(limit = 20, offset = 0): Promise<CasePage> {
  return api<CasePage>(`/cases?limit=${limit}&offset=${offset}`);
}

export async function getCase(id: string): Promise<CaseRow> {
  return api<CaseRow>(`/cases/${id}`);
}

export async function getHistory(id: string): Promise<HistoryRow[]> {
  return api<HistoryRow[]>(`/cases/${id}/history`);
}
