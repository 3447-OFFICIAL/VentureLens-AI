"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { MeContext } from "@/components/me";
import { Loading } from "@/components/ui";
import { api, useData } from "@/lib/api";
import type { Me } from "@/lib/types";

const NAV: [string, [string, string][]][] = [
  ["Today", [["/dashboard", "Overview"], ["/dashboard/alerts", "Alerts"], ["/dashboard/search", "Search"], ["/dashboard/tasks", "Tasks"]]],
  ["Deals", [["/dashboard/pipeline", "Pipeline"], ["/dashboard/companies", "Companies"], ["/dashboard/diligence", "Diligence"],
    ["/dashboard/committee", "Committee"], ["/dashboard/memos", "Memos"]]],
  ["Fund", [["/dashboard/portfolio", "Portfolio"], ["/dashboard/analytics", "Analytics"]]],
  ["Firm", [["/dashboard/settings", "Settings"], ["/dashboard/account", "Account"]]],
];

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const { data: me, error } = useData<Me>("/auth/me");
  const pathname = usePathname();
  const [menu, setMenu] = useState(false);
  if (!me) return <Loading error={error} />;

  async function signOut() {
    await api("/auth/logout", "POST");
    window.location.assign("/login");
  }

  return (
    <MeContext.Provider value={me}>
      <a href="#content" className="sr-only focus:not-sr-only focus:p-2">Skip to content</a>
      <div className="flex min-h-screen flex-col md:flex-row">
        <aside className="bg-side p-4 text-side-foreground md:w-56 md:shrink-0" onKeyDown={(e) => {
          if (e.key !== "Escape" || !menu) return;
          setMenu(false);
          e.currentTarget.querySelector<HTMLButtonElement>("[aria-controls=menu]")?.focus();
        }}>
          <div className="flex items-center justify-between gap-3">
            <div className="min-w-0">
              <p className="font-serif text-lg font-semibold">VentureLens</p>
              <p className="truncate text-xs text-side-muted">{me.firm.name}</p>
            </div>
            <button type="button" aria-expanded={menu} aria-controls="menu" onClick={() => setMenu(!menu)}
              className="rounded-md border border-side-muted/40 px-4 py-2.5 text-sm font-medium md:hidden">
              {menu ? "Close" : "Menu"}
            </button>
          </div>
          <div id="menu" className={`${menu ? "block" : "hidden"} md:block`}>
            <nav aria-label="Main" className="mt-4 flex flex-col gap-1">
              {NAV.map(([group, links]) => (
                <div key={group} role="group" aria-label={group} className="flex flex-col gap-1 border-t border-side-muted/25 pt-2 first:border-t-0 first:pt-0">
                  {links.map(([href, label]) => {
                    const active = href === "/dashboard" ? pathname === href : pathname.startsWith(href);
                    return (
                      <Link key={href} href={href} aria-current={active ? "page" : undefined} onClick={() => setMenu(false)}
                        className={`rounded-md px-3 py-2.5 text-sm md:py-1.5 ${active ? "bg-side-active font-medium" : "text-side-muted hover:text-side-foreground"}`}>
                        {label}
                      </Link>
                    );
                  })}
                </div>
              ))}
            </nav>
            <div className="mt-4 border-t border-side-muted/25 pt-4">
              <p className="truncate text-sm">{me.full_name}</p>
              <p className="mb-3 text-xs text-side-muted">{me.role}</p>
              <button type="button" onClick={signOut} className="rounded-md border border-side-muted/40 px-3 py-2 text-sm font-medium hover:bg-side-active">Sign out</button>
            </div>
          </div>
        </aside>
        <main id="content" className="min-w-0 flex-1 space-y-6 p-4 md:p-8">
          {!me.ai_enabled && (
            <p className="rounded-md border border-warn/50 px-3 py-2 text-sm text-warn">
              AI analysis and written answers are off until your server admin adds an Anthropic API key (ANTHROPIC_API_KEY). Everything else works.
            </p>
          )}
          {me.mfa_setup_required && pathname !== "/dashboard/account" ? (
            <p role="alert" className="rounded-md border border-warn/50 px-3 py-2 text-sm text-warn">
              Your firm requires two-factor sign-in. <Link href="/dashboard/account" className="underline">Set it up to continue</Link>.
            </p>
          ) : children}
        </main>
      </div>
    </MeContext.Provider>
  );
}
