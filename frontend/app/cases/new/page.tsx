"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { INPUT_CLASS, LABEL_CLASS } from "@/components/ui/Input";
import { DISPUTE_CATEGORIES, REQUEST_CATEGORIES, humanise } from "@/lib/cases";
import { getTransactions, type Transaction } from "@/lib/customers";
import { ensureCsrf } from "@/lib/session";

export default function NewCasePage() {
  const router = useRouter();
  const [caseType, setCaseType] = useState("DISPUTE");
  const [category, setCategory] = useState(DISPUTE_CATEGORIES[0]);
  const [description, setDescription] = useState("");
  const [transactionId, setTransactionId] = useState("");
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  // One key for this form, reused by every retry. Generating it per attempt would give each
  // click a new key and let a double click create two cases.
  const idempotencyKey = useRef(crypto.randomUUID());

  useEffect(() => {
    getTransactions({ limit: 50 })
      .then((page) => setTransactions(page.items))
      .catch(() => setTransactions([]));
  }, []);

  const categories = caseType === "DISPUTE" ? DISPUTE_CATEGORIES : REQUEST_CATEGORIES;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const token = await ensureCsrf();
      const response = await fetch("/api/v1/cases", {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": token,
          "Idempotency-Key": idempotencyKey.current,
        },
        body: JSON.stringify({
          case_type: caseType,
          category,
          description,
          transaction_id: caseType === "DISPUTE" ? transactionId || null : null,
        }),
      }).then((res) => res.json());
      if (!response.success) throw new Error(response.error.message);
      // A new key after success, so a later case is not mistaken for a retry of this one.
      idempotencyKey.current = crypto.randomUUID();
      router.push(`/cases/${response.data.id}`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not submit");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-xl flex-col gap-6">
      <h1 className="text-2xl font-semibold text-slate-900">Raise a case</h1>
      <form onSubmit={submit} className="flex flex-col gap-4 text-sm">
        <label className={LABEL_CLASS}>
          Type
          <select
            value={caseType}
            onChange={(event) => {
              setCaseType(event.target.value);
              setCategory(
                event.target.value === "DISPUTE" ? DISPUTE_CATEGORIES[0] : REQUEST_CATEGORIES[0],
              );
            }}
            className={INPUT_CLASS}
          >
            <option value="DISPUTE">Dispute a transaction</option>
            <option value="SERVICE_REQUEST">Service request</option>
          </select>
        </label>

        {caseType === "DISPUTE" ? (
          <label className={LABEL_CLASS}>
            Transaction
            <select
              required
              value={transactionId}
              onChange={(event) => setTransactionId(event.target.value)}
              className={INPUT_CLASS}
            >
              <option value="">Choose one</option>
              {transactions.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.transaction_date.slice(0, 10)} · {row.merchant_name} · {row.amount}
                </option>
              ))}
            </select>
          </label>
        ) : null}

        <label className={LABEL_CLASS}>
          Category
          <select
            value={category}
            onChange={(event) => setCategory(event.target.value)}
            className={INPUT_CLASS}
          >
            {categories.map((value) => (
              <option key={value} value={value}>
                {humanise(value)}
              </option>
            ))}
          </select>
        </label>

        <label className={LABEL_CLASS}>
          What happened
          <textarea
            required
            minLength={20}
            rows={5}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            className={INPUT_CLASS}
          />
          <span className="text-xs font-normal text-slate-500">At least 20 characters.</span>
        </label>

        {error ? <p role="alert" className="text-rose-600">{error}</p> : null}
        <button
          type="submit"
          disabled={busy}
          className="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white transition hover:bg-indigo-700 disabled:opacity-50"
        >
          {busy ? "Submitting…" : "Submit case"}
        </button>
      </form>
    </div>
  );
}
