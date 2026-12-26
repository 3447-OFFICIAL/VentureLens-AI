"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { MeContext } from "@/components/me";
import { Button, Loading } from "@/components/ui";
import { api, useData } from "@/lib/api";
import type { Me } from "@/lib/types";

const NAV = [
  ["/dashboard", "Overview"],
  ["/dashboard/pipeline", "Pipeline"],
  ["/dashboard/companies", "Companies"],
  ["/dashboard/memos", "Memos"],
  ["/dashboard/portfolio", "Portfolio"],
  ["/dashboard/tasks", "Tasks"],
  ["/dashboard/settings", "Settings"],
  ["/dashboard/account", "Account"],
];

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const { data: me, error } = useData<Me>("/auth/me");
  const pathname = usePathname();
  if (!me) return <Loading error={error} />;

  async function signOut() {
    await api("/auth/logout", "POST");
    window.location.assign("/login");
  }

  return (
    <MeContext.Provider value={me}>
      <a href="#content" className="sr-only focus:not-sr-only focus:p-2">Skip to content</a>
      <div className="flex min-h-screen flex-col md:flex-row">
        <aside className="border-b border-border p-4 md:w-56 md:shrink-0 md:border-r md:border-b-0">
          <p className="font-semibold tracking-tight">VentureLens</p>
          <p className="mb-4 truncate text-xs text-muted-foreground">{me.firm.name}</p>
          <nav aria-label="Main" className="flex gap-1 overflow-x-auto md:flex-col">
            {NAV.map(([href, label]) => {
              const active = href === "/dashboard" ? pathname === href : pathname.startsWith(href);
              return (
                <Link key={href} href={href} aria-current={active ? "page" : undefined}
                  className={`rounded-md px-3 py-2 text-sm whitespace-nowrap ${active ? "bg-accent font-medium" : "text-muted-foreground hover:text-foreground"}`}>
                  {label}
                </Link>
              );
            })}
          </nav>
          <div className="mt-4 hidden border-t border-border pt-4 md:block">
            <p className="truncate text-sm">{me.full_name}</p>
            <p className="mb-2 text-xs text-muted-foreground">{me.role}</p>
          </div>
          <Button variant="ghost" onClick={signOut} className="mt-2">Sign out</Button>
        </aside>
        <main id="content" className="min-w-0 flex-1 space-y-6 p-4 md:p-8">
          {!me.ai_enabled && (
            <p className="rounded-md border border-amber-900 px-3 py-2 text-sm text-amber-300">
              AI analysis is off because the server has no ANTHROPIC_API_KEY. Search and every other feature still work.
            </p>
          )}
          {me.mfa_setup_required && pathname !== "/dashboard/account" ? (
            <p role="alert" className="rounded-md border border-amber-900 px-3 py-2 text-sm text-amber-300">
              Your firm requires two-factor sign-in. <Link href="/dashboard/account" className="underline">Set it up to continue</Link>.
            </p>
          ) : children}
        </main>
      </div>
    </MeContext.Provider>
  );
}
