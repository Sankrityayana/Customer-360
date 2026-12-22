import { humanise } from "@/lib/format";

// Light surfaces need dark text: the previous pale text was invisible on white.
const TONES: Record<string, string> = {
  POSTED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  PENDING: "bg-amber-50 text-amber-700 border-amber-200",
  REVERSED: "bg-rose-50 text-rose-700 border-rose-200",
  SUBMITTED: "bg-sky-50 text-sky-700 border-sky-200",
  ASSIGNED: "bg-indigo-50 text-indigo-700 border-indigo-200",
  UNDER_REVIEW: "bg-violet-50 text-violet-700 border-violet-200",
  AWAITING_CUSTOMER: "bg-amber-50 text-amber-700 border-amber-200",
  ESCALATED: "bg-orange-50 text-orange-700 border-orange-200",
  RESOLVED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  REJECTED: "bg-rose-50 text-rose-700 border-rose-200",
  CLOSED: "bg-slate-100 text-slate-600 border-slate-200",
};

export function StatusBadge({ status }: { status: string }) {
  const tone = TONES[status] ?? "bg-slate-100 text-slate-600 border-slate-200";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${tone}`}
    >
      {humanise(status)}
    </span>
  );
}
