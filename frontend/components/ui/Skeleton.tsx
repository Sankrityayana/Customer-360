export function SkeletonRows({ rows = 5 }: { rows?: number }) {
  // Same height as a real row, so the table does not jump when data arrives.
  return (
    <div className="flex flex-col gap-2" aria-hidden="true">
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="h-9 animate-pulse rounded bg-neutral-800/60" />
      ))}
    </div>
  );
}

export function SkeletonBlock({ className = "h-24" }: { className?: string }) {
  return <div className={`animate-pulse rounded bg-neutral-800/60 ${className}`} aria-hidden="true" />;
}
