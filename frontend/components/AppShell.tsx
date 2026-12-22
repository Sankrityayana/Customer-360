"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { currentSession, ensureCsrf, type Session } from "@/lib/session";

const LINKS = [
  { href: "/transactions", label: "Transactions" },
  { href: "/cases", label: "Cases" },
  { href: "/profile", label: "Profile" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [session, setSession] = useState<Session | null>(null);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    currentSession()
      .then(setSession)
      .finally(() => setChecked(true));
  }, [pathname]);

  async function signOut() {
    const token = await ensureCsrf();
    await fetch("/api/v1/auth/logout", {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRF-Token": token },
    });
    setSession(null);
    router.push("/");
  }

  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-neutral-800">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 sm:px-8">
          <Link href="/" className="font-semibold">
            Customer 360
          </Link>

          {session ? (
            <nav aria-label="Main" className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
              {LINKS.map((link) => (
                <Link
                  key={link.href}
                  href={link.href}
                  aria-current={pathname === link.href ? "page" : undefined}
                  className={
                    pathname === link.href
                      ? "underline underline-offset-4"
                      : "text-neutral-400 hover:text-neutral-100"
                  }
                >
                  {link.label}
                </Link>
              ))}
            </nav>
          ) : null}

          <div className="ml-auto flex items-center gap-3 text-sm">
            {!checked ? null : session ? (
              <>
                <span className="hidden text-neutral-500 sm:inline">{session.email}</span>
                <button onClick={signOut} className="underline">
                  Sign out
                </button>
              </>
            ) : (
              <Link href="/login" className="underline">
                Sign in
              </Link>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:px-8">{children}</main>

      <footer className="border-t border-neutral-800 px-4 py-4 text-xs text-neutral-500 sm:px-8">
        Synthetic data only. No real customer information.
      </footer>
    </div>
  );
}
