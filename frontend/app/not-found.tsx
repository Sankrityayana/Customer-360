import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex flex-col items-start gap-3">
      <h1 className="text-2xl font-semibold text-slate-900">Page not found</h1>
      <p className="text-sm text-slate-500">
        That page does not exist. It may have been a mistyped address.
      </p>
      <Link className="text-sm font-medium text-indigo-600 hover:text-indigo-700" href="/">
        Go to the home page
      </Link>
    </div>
  );
}
