import { dateText, dateTimeText } from "@/lib/format";

export function DateText({ iso }: { iso: string }) {
  return (
    <time dateTime={iso} className="whitespace-nowrap">
      {dateText(iso)}
    </time>
  );
}

export function DateTimeText({ iso }: { iso: string }) {
  return (
    <time dateTime={iso} className="whitespace-nowrap">
      {dateTimeText(iso)}
    </time>
  );
}
