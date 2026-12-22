import Link from "next/link";

import { LoginForm } from "@/components/LoginForm";

export default function LoginPage() {
  return (
    <div className="flex max-w-sm flex-col gap-6 py-8">
      <h1 className="text-2xl font-semibold">Sign in</h1>
      <LoginForm />
      <p className="text-sm text-neutral-400">
        No account? <Link className="underline" href="/register">Register</Link>
        {" · "}
        <Link className="underline" href="/reset-password">Forgot password</Link>
      </p>
    </div>
  );
}
