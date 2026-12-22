import Link from "next/link";

import { RegisterForm } from "@/components/RegisterForm";

export default function RegisterPage() {
  return (
    <div className="mx-auto flex w-full max-w-sm flex-col gap-6 py-12">
      <h1 className="text-2xl font-semibold text-slate-900">Create an account</h1>
      <RegisterForm />
      <p className="text-sm text-slate-500">
        Already registered? <Link className="font-medium text-indigo-600 hover:text-indigo-700" href="/login">Sign in</Link>
      </p>
    </div>
  );
}
