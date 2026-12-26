"use client";

import Link from "next/link";
import { useState } from "react";
import { Badge, Button, Empty, Loading, PageHeader, Pager } from "@/components/ui";
import { useData } from "@/lib/api";

type Alert = { kind: "runway" | "diligence" | "task"; company_id: string | null; message: string };
const KINDS = { runway: "Runway", diligence: "Diligence", task: "Overdue task" };
const PAGE = 25;

export default function Alerts() {
  const { data, error } = useData<{ alerts: Alert[] }>("/dashboard");
  const [kind, setKind] = useState<Alert["kind"] | "">("");
  const [page, setPage] = useState(0);
  if (!data) return <Loading error={error} />;
  const shown = data.alerts.filter((a) => !kind || a.kind === kind);

  return (
    <>
      <PageHeader title="Alerts" subtitle="Short runway, flagged diligence and overdue tasks. An alert goes away when its cause does." />
      <div role="group" aria-label="Show" className="flex flex-wrap gap-2">
        {(["", "runway", "diligence", "task"] as const).map((k) => (
          <Button key={k} variant={kind === k ? "primary" : "ghost"} aria-pressed={kind === k} onClick={() => { setKind(k); setPage(0); }}>
            {k ? KINDS[k] : "All"} ({data.alerts.filter((a) => !k || a.kind === k).length})
          </Button>
        ))}
      </div>
      <ul className="divide-y divide-border rounded-lg border border-border bg-card">
        {shown.length === 0 && <li className="px-4"><Empty>Nothing needs attention here.</Empty></li>}
        {shown.slice(page * PAGE, (page + 1) * PAGE).map((alert, i) => (
          <li key={i} className="flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
            <Badge tone={alert.kind === "task" ? "warn" : "bad"}>{KINDS[alert.kind]}</Badge>
            <Link href={alert.company_id ? `/dashboard/companies/${alert.company_id}` : "/dashboard/tasks"} className="min-w-0 flex-1 text-primary underline">
              {alert.message}
            </Link>
          </li>
        ))}
      </ul>
      <Pager label="alerts" page={page} more={(page + 1) * PAGE < shown.length} onChange={setPage} />
    </>
  );
}
