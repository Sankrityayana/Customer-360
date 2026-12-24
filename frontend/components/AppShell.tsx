"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { onSessionExpired } from "@/lib/api";
import { currentSession, ensureCsrf, type Session } from "@/lib/session";

const CUSTOMER_LINKS = [
  { href: "/transactions", label: "Transactions" },
  { href: "/cases", label: "Cases" },
  { href: "/profile", label: "Profile" },
];

const STAFF_ROLES = ["AGENT", "SUPERVISOR", "ADMIN"];
const ADMIN_ROLES = ["ADMIN"];
const SUPERVISOR_ROLES = ["SUPERVISOR", "ADMIN"];

function Mark() {
  return (
    <span
      aria-hidden="true"
      className="flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-600 text-xs font-bold text-white"
    >
      C
    </span>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [session, setSession] = useState<Session | null>(null);
  const [checked, setChecked] = useState(false);
  const [unreachable, setUnreachable] = useState(false);

  useEffect(() => {
    // When the session cannot be refreshed, send the user to sign in rather than leave them
    // looking at panels that will never fill.
    onSessionExpired(() => router.push("/login"));
    return () => onSessionExpired(null);
  }, [router]);

  useEffect(() => {
    currentSession()
      .then((active) => {
        setSession(active);
        setUnreachable(false);
      })
      .catch(() => setUnreachable(true))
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
      <header className="sticky top-0 z-10 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-8 gap-y-2 px-4 py-3 sm:px-8">
          <Link href="/" className="flex items-center gap-2 font-semibold text-slate-900">
            <Mark />
            Customer 360
          </Link>

          {session ? (
            <nav aria-label="Main" className="flex flex-wrap gap-x-1 text-sm">
              {/* Staff have no customer profile, so the customer links would all 404. */}
              {(STAFF_ROLES.includes(session.role)
                ? [
                    { href: "/agent", label: "Agent queue" },
                    ...(SUPERVISOR_ROLES.includes(session.role)
                      ? [
                          { href: "/supervisor", label: "Supervisor" },
                          { href: "/analytics", label: "Analytics" },
                        ]
                      : []),
                    ...(ADMIN_ROLES.includes(session.role)
                      ? [{ href: "/admin", label: "Admin" }]
                      : []),
                  ]
                : CUSTOMER_LINKS
              )
                .concat([{ href: "/notifications", label: "Notifications" }])
                .map((link) => {
                const active = pathname === link.href || pathname.startsWith(`${link.href}/`);
                return (
                  <Link
                    key={link.href}
                    href={link.href}
                    aria-current={active ? "page" : undefined}
                    className={
                      active
                        ? "rounded-lg bg-indigo-50 px-3 py-1.5 font-medium text-indigo-700"
                        : "rounded-lg px-3 py-1.5 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                    }
                  >
                    {link.label}
                  </Link>
                );
              })}
            </nav>
          ) : null}

          <div className="ml-auto flex items-center gap-4 text-sm">
            {!checked ? null : unreachable ? (
              <span className="text-slate-500">Cannot reach the server</span>
            ) : session ? (
              <>
                <span className="hidden text-slate-500 sm:inline">{session.email}</span>
                <button onClick={signOut} className="font-medium text-slate-700 hover:text-slate-900">
                  Sign out
                </button>
              </>
            ) : (
              <Link
                href="/login"
                className="rounded-lg bg-indigo-600 px-3 py-1.5 font-medium text-white hover:bg-indigo-700"
              >
                Sign in
              </Link>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-8">{children}</main>

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto max-w-6xl px-4 py-4 text-xs text-slate-500 sm:px-8">
          Customer 360 · Synthetic data only. No real customer information.
        </div>
      </footer>
    </div>
  );
}
