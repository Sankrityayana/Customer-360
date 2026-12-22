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
    <div className="flex flex-col items-start gap-2 rounded border border-dashed border-neutral-700 p-6">
      <p className="text-sm font-medium">{title}</p>
      <p className="text-sm text-neutral-400">{hint}</p>
      {actionHref && actionLabel ? (
        <Link className="text-sm underline" href={actionHref}>
          {actionLabel}
        </Link>
      ) : null}
    </div>
  );
}
