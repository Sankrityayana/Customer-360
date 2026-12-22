import { humanise } from "@/lib/format";

// Colour carries meaning only if it is used consistently; every status maps to exactly one.
const TONES: Record<string, string> = {
  POSTED: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  PENDING: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  REVERSED: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  SUBMITTED: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  ASSIGNED: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
  UNDER_REVIEW: "bg-violet-500/15 text-violet-300 border-violet-500/30",
  AWAITING_CUSTOMER: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  ESCALATED: "bg-orange-500/15 text-orange-300 border-orange-500/30",
  RESOLVED: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  REJECTED: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  CLOSED: "bg-neutral-500/15 text-neutral-300 border-neutral-500/30",
};

export function StatusBadge({ status }: { status: string }) {
  const tone = TONES[status] ?? "bg-neutral-500/15 text-neutral-300 border-neutral-500/30";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${tone}`}
    >
      {humanise(status)}
    </span>
  );
}
