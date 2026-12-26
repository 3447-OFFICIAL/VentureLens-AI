"use client";

import Link from "next/link";
import { Card, Empty, Loading, PageHeader, Stat } from "@/components/ui";
import { useData } from "@/lib/api";
import { money } from "@/lib/format";

type Dashboard = {
  companies: number;
  stages: { stage: string; count: number; amount: number }[];
  alerts: { kind: string; company_id: string | null; message: string }[];
};
const ORDER = ["Lead", "Screen", "Diligence", "IC", "Term Sheet", "Closed", "Passed"];

export default function Overview() {
  const { data, error } = useData<Dashboard>("/dashboard");
  if (!data) return <Loading error={error} />;
  const open = data.stages.filter((s) => s.stage !== "Closed" && s.stage !== "Passed");
  const largest = Math.max(1, ...data.stages.map((s) => s.amount));

  return (
    <>
      <PageHeader title="Overview" subtitle="What needs attention across your pipeline and portfolio." />
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Companies tracked" value={data.companies} />
        <Stat label="Open deals" value={open.reduce((n, s) => n + s.count, 0)} />
        <Stat label="Open deal value" value={money(open.reduce((n, s) => n + s.amount, 0))} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Needs attention">
          {data.alerts.length === 0 && <Empty>No runway, diligence or overdue alerts.</Empty>}
          <ul className="space-y-2">
            {data.alerts.map((alert, i) => (
              <li key={i} className="rounded-md border border-border px-3 py-2 text-sm">
                <Link href={alert.company_id ? `/dashboard/companies/${alert.company_id}` : "/dashboard/tasks"} className="hover:underline">
                  {alert.message}
                </Link>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Pipeline value by stage">
          {data.stages.length === 0 && (
            <Empty>
              No deals yet. <Link href="/dashboard/companies" className="underline">Add a company</Link> to start.
            </Empty>
          )}
          <ul className="space-y-3">
            {[...data.stages].sort((a, b) => ORDER.indexOf(a.stage) - ORDER.indexOf(b.stage)).map((s) => (
              <li key={s.stage} className="text-sm">
                <div className="flex justify-between">
                  <span>{s.stage}</span>
                  <span className="text-muted-foreground tabular-nums">{s.count} · {money(s.amount)}</span>
                </div>
                <div aria-hidden className="mt-1 h-1.5 rounded bg-muted">
                  <div className="h-1.5 rounded bg-primary" style={{ width: `${(s.amount / largest) * 100}%` }} />
                </div>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}
