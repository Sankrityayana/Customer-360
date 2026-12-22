import Link from "next/link";

import { RegisterForm } from "@/components/RegisterForm";

export default function RegisterPage() {
  return (
    <div className="flex max-w-sm flex-col gap-6 py-8">
      <h1 className="text-2xl font-semibold">Create an account</h1>
      <RegisterForm />
      <p className="text-sm text-neutral-400">
        Already registered? <Link className="underline" href="/login">Sign in</Link>
      </p>
    </div>
  );
}
