export function SkeletonRows({ rows = 5 }: { rows?: number }) {
  // Same height as a real row, so the table does not jump when data arrives.
  return (
    <div className="flex flex-col gap-2 p-5" aria-hidden="true">
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="h-9 animate-pulse rounded bg-slate-100" />
      ))}
    </div>
  );
}

export function SkeletonBlock({ className = "h-24" }: { className?: string }) {
  return <div className={`animate-pulse rounded-xl bg-slate-100 ${className}`} aria-hidden="true" />;
}
