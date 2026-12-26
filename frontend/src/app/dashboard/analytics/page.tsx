"use client";

import Link from "next/link";
import { useState } from "react";
import { Card, Empty, Field, Input, Loading, PageHeader, Pager, Select, Stat, Table } from "@/components/ui";
import { useData } from "@/lib/api";
import { money } from "@/lib/format";

type Row = {
  company_id: string; name: string; sector: string; deal_stages: string[]; arr: number | null;
  monthly_burn: number | null; cash: number | null; runway_months: number | null; score: number | null; coverage: number | null;
};
const STAGES = ["Lead", "Screen", "Diligence", "IC", "Term Sheet", "Closed", "Passed"];
const PAGE = 50;

/** One series, so one colour; every bar is labelled with its value. */
function Bars({ title, data }: { title: string; data: [string, number][] }) {
  const most = Math.max(1, ...data.map(([, n]) => n));
  return (
    <Card title={title}>
      {data.length === 0 && <Empty>Nothing to show yet.</Empty>}
      <ul className="space-y-3">
        {data.map(([label, count]) => (
          <li key={label} className="text-sm">
            <div className="flex justify-between gap-3"><span>{label}</span><span className="tabular-nums">{count}</span></div>
            <div aria-hidden className="mt-1 h-1.5 rounded bg-muted">
              <div className="h-1.5 rounded bg-primary" style={{ width: `${(count / most) * 100}%` }} />
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}

const median = (values: number[]) => {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
};

export default function Analytics() {
  const [asOf, setAsOf] = useState("");
  const [sector, setSector] = useState("");
  const [page, setPage] = useState(0);
  const known = asOf ? `known_at=${asOf}T23:59:59Z` : "";
  const { data, error } = useData<Row[]>(`/analytics?${known}`);
  const rows = (data ?? []).filter((r) => !sector || r.sector === sector);
  const count = (labels: string[], values: string[]): [string, number][] =>
    labels.map((label): [string, number] => [label, values.filter((v) => v === label).length]).filter(([, n]) => n > 0);
  const sectors = [...new Set((data ?? []).map((r) => r.sector))].sort();
  const scores = rows.flatMap((r) => (r.score == null ? [] : [r.score]));
  const exportUrl = `/api/v1/analytics/export.csv?${known}${sector ? `&sector=${encodeURIComponent(sector)}` : ""}`;

  return (
    <>
      <PageHeader title="Analytics" subtitle="Companies, scores and reported figures, as your firm knew them on a date."
        actions={<a href={exportUrl} className="rounded-md border border-border px-3 py-2 text-sm font-medium hover:bg-accent">Export CSV</a>} />
      <div className="flex flex-wrap gap-3">
        <Field label="Figures as known on" className="w-full sm:w-52">
          <Input type="date" value={asOf} onChange={(e) => { setAsOf(e.target.value); setPage(0); }} />
        </Field>
        <Field label="Sector" className="w-full sm:w-52">
          <Select value={sector} onChange={(e) => { setSector(e.target.value); setPage(0); }}>
            <option value="">All sectors</option>
            {sectors.map((s) => <option key={s}>{s}</option>)}
          </Select>
        </Field>
      </div>
      {!data ? <Loading error={error} /> : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Companies" value={rows.length} />
            <Stat label="With a score" value={scores.length} />
            <Stat label="Median score" value={median(scores) ?? "—"} />
            <Stat label="Under 12 months of runway" value={rows.filter((r) => r.runway_months != null && r.runway_months < 12).length} />
          </div>
          <div className="grid gap-6 lg:grid-cols-2">
            <Bars title="Deals by stage today" data={count(STAGES, rows.flatMap((r) => r.deal_stages))} />
            <Bars title="Companies by sector" data={count(sectors, rows.map((r) => r.sector)).sort((a, b) => b[1] - a[1])} />
          </div>
          <Table label="Company figures" head={["Company", "Score", "Evidence", "ARR", "Monthly burn", "Cash", "Runway"]}
            empty={rows.length === 0 ? "No companies yet." : undefined}>
            {rows.slice(page * PAGE, (page + 1) * PAGE).map((r) => (
              <tr key={r.company_id} className="tabular-nums">
                <td className="min-w-40"><Link href={`/dashboard/companies/${r.company_id}`} className="text-primary underline">{r.name}</Link></td>
                <td>{r.score ?? "—"}</td>
                <td>{r.coverage == null ? "—" : `${Math.round(r.coverage * 100)}%`}</td>
                <td>{money(r.arr)}</td>
                <td>{money(r.monthly_burn)}</td>
                <td>{money(r.cash)}</td>
                <td className="whitespace-nowrap">{r.runway_months == null ? "—" : `${r.runway_months} mo`}</td>
              </tr>
            ))}
          </Table>
          <Pager label="companies" page={page} more={(page + 1) * PAGE < rows.length} onChange={setPage} />
        </>
      )}
    </>
  );
}
