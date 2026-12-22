const SYMBOLS: Record<string, string> = { GBP: "£", USD: "$", EUR: "€", INR: "₹" };

export function money(amount: string, currency: string): string {
  // Amounts arrive as "39.06" strings from the API; Number() keeps the pence intact.
  const value = Number(amount);
  if (!Number.isFinite(value)) return `${currency} ${amount}`;
  const symbol = SYMBOLS[currency];
  const formatted = value.toLocaleString("en-GB", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return symbol ? `${symbol}${formatted}` : `${currency} ${formatted}`;
}

export function dateText(iso: string): string {
  // Fixed format, not the browser locale: a screenshot in a demo should read the same
  // everywhere, and 03/04 is ambiguous between March and April.
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso.slice(0, 10);
  return date.toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

export function dateTimeText(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return `${dateText(iso)} ${date.toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  })}`;
}

export function humanise(value: string): string {
  return value
    .toLowerCase()
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}
