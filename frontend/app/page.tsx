import { api } from "@/lib/api";

type Health = { status: string };

export default async function Home() {
  let status = "unreachable";
  let detail = "";

  try {
    const health = await api<Health>("/health");
    status = health.status;
  } catch (error) {
    detail = error instanceof Error ? error.message : "unknown error";
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col justify-center gap-6 p-8">
      <h1 className="text-3xl font-semibold">Customer 360</h1>
      <p className="text-neutral-400">
        Service and dispute management. Synthetic data only.
      </p>
      <dl className="rounded border border-neutral-800 p-4 text-sm">
        <dt className="text-neutral-500">API</dt>
        <dd className={status === "ok" ? "text-emerald-400" : "text-red-400"}>
          {status}
          {detail ? ` — ${detail}` : ""}
        </dd>
      </dl>
    </main>
  );
}
