import { api } from "@/lib/api";

export type Profile = { id: string; full_name: string; phone: string | null; email: string };
export type Transaction = {
  id: string;
  transaction_reference: string;
  merchant_name: string;
  amount: string;
  currency: string;
  transaction_date: string;
  status: string;
};
export type TransactionPage = {
  items: Transaction[];
  total: number;
  limit: number;
  offset: number;
};

export async function getProfile(): Promise<Profile> {
  return api<Profile>("/customers/me");
}

export async function getTransactions(params: {
  status?: string;
  search?: string;
  limit?: number;
  offset?: number;
}): Promise<TransactionPage> {
  const query = new URLSearchParams();
  if (params.status) query.set("status", params.status);
  if (params.search) query.set("search", params.search);
  query.set("limit", String(params.limit ?? 10));
  query.set("offset", String(params.offset ?? 0));
  return api<TransactionPage>(`/customers/me/transactions?${query.toString()}`);
}

export async function getTransaction(id: string): Promise<Transaction> {
  return api<Transaction>(`/customers/me/transactions/${id}`);
}
