import Link from "next/link";

import { LoginForm } from "@/components/LoginForm";

export default function LoginPage() {
  return (
    <div className="mx-auto flex w-full max-w-sm flex-col gap-6 py-12">
      <h1 className="text-2xl font-semibold text-slate-900">Sign in</h1>
      <LoginForm />
      <p className="text-sm text-slate-500">
        No account? <Link className="font-medium text-indigo-600 hover:text-indigo-700" href="/register">Register</Link>
        {" · "}
        <Link className="font-medium text-indigo-600 hover:text-indigo-700" href="/reset-password">Forgot password</Link>
      </p>
    </div>
  );
}
