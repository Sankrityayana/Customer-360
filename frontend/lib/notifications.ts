import { api } from "@/lib/api";
import { post } from "@/lib/session";

export type NotificationRow = {
  id: string;
  case_id: string | null;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
};

export type NotificationPage = {
  items: NotificationRow[];
  total: number;
  unread: number;
  limit: number;
  offset: number;
};

export function listNotifications() {
  return api<NotificationPage>("/notifications?limit=20&offset=0");
}

export function markRead(id: string) {
  return post<NotificationRow>(`/notifications/${id}/read`, {});
}

export function markAllRead() {
  return post<{ marked: number }>("/notifications/read-all", {});
}
