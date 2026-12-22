import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex flex-col items-start gap-3">
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="text-sm text-neutral-400">
        That page does not exist. It may have been a mistyped address.
      </p>
      <Link className="text-sm underline" href="/">
        Go to the home page
      </Link>
    </div>
  );
}
