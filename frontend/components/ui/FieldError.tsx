export function FieldError({ message, id }: { message?: string; id?: string }) {
  if (!message) return null;
  // role="alert" is what makes a screen reader announce it; a red span alone does not.
  return (
    <span id={id} role="alert" className="text-xs text-rose-600">
      {message}
    </span>
  );
}
