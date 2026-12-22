import Link from "next/link";

export function EmptyState({
  title,
  hint,
  actionHref,
  actionLabel,
}: {
  title: string;
  hint: string;
  actionHref?: string;
  actionLabel?: string;
}) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-12 text-center">
      <p className="text-sm font-medium text-slate-900">{title}</p>
      <p className="max-w-sm text-sm text-slate-500">{hint}</p>
      {actionHref && actionLabel ? (
        <Link className="mt-1 text-sm font-medium text-indigo-600 hover:text-indigo-700" href={actionHref}>
          {actionLabel}
        </Link>
      ) : null}
    </div>
  );
}
