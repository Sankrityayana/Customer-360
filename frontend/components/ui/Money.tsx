import { money } from "@/lib/format";

export function Money({ amount, currency }: { amount: string; currency: string }) {
  return <span className="tabular-nums">{money(amount, currency)}</span>;
}
