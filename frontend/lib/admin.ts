import { api } from "@/lib/api";

export type AdminUser = {
  id: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
};

export type AdminUserPage = { items: AdminUser[]; total: number; limit: number; offset: number };

export type AuditRow = {
  id: string;
  actor_id: string | null;
  action: string;
  target_id: string | null;
  detail: string;
  created_at: string;
};

export type AuditPage = { items: AuditRow[]; total: number; limit: number; offset: number };

export function listUsers(search: string, limit = 20, offset = 0) {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (search) query.set("search", search);
  return api<AdminUserPage>(`/admin/users?${query.toString()}`);
}

export function listAudit(limit = 20, offset = 0) {
  return api<AuditPage>(`/admin/audit?limit=${limit}&offset=${offset}`);
}

export const ROLES = ["CUSTOMER", "AGENT", "SUPERVISOR", "ADMIN"];
