"use client";

import { useState } from "react";
import { useMe } from "@/components/me";
import { Button, Card, Empty, ErrorNote, Field, Form, Input, Loading, Select, Stat, useAction } from "@/components/ui";
import { api, useData } from "@/lib/api";
import { day, money, multiple, percent } from "@/lib/format";
import type { CashFlows, Metrics } from "@/lib/types";

const NAMES: Record<string, string> = { arr: "ARR", monthly_burn: "Monthly burn", cash: "Cash", gross_margin: "Gross margin (%)", headcount: "Headcount" };
const show = (name: string, value: number) => (name === "headcount" || name === "gross_margin" ? value.toLocaleString("en-US") : money(value));

function ReportLink({ companyId }: { companyId: string }) {
  const [url, setUrl] = useState("");
  const action = useAction();
  return (
    <div className="mt-4 space-y-2 border-t border-border pt-4">
      <p className="text-sm text-muted-foreground">A reporting link lets the company send its numbers without an account. It lasts 30 days.</p>
      <ErrorNote message={action.error} />
      <span className="flex gap-2">
        <Button variant="ghost" disabled={action.busy} onClick={() => action.run(async () => {
          const { path } = await api<{ path: string }>(`/companies/${companyId}/report-link`, "POST");
          setUrl(`${window.location.origin}${path}`);
        })}>New reporting link</Button>
        <Button variant="danger" disabled={action.busy} onClick={() => {
          if (!window.confirm("Turn off this company's reporting link? Anyone holding it can no longer send numbers.")) return;
          action.run(async () => {
            await api(`/companies/${companyId}/report-link`, "DELETE");
            setUrl("");
          });
        }}>Turn off link</Button>
      </span>
      {url && <Field label="Send this to the company (shown once)"><Input readOnly value={url} onFocus={(e) => e.target.select()} /></Field>}
    </div>
  );
}

export function Numbers({ companyId }: { companyId: string }) {
  const { canWrite, isAdmin } = useMe();
  const metrics = useData<Metrics>(`/companies/${companyId}/metrics`);
  const cash = useData<CashFlows>(`/companies/${companyId}/cashflows`);
  const removal = useAction();
  if (!metrics.data || !cash.data) return <Loading error={metrics.error ?? cash.error} />;
  const { performance, flows } = cash.data;

  return (
    <div className="grid gap-6 xl:grid-cols-2">
      <Card title="Operating metrics">
        <p className="mb-3 text-sm text-muted-foreground">
          Runway: {metrics.data.runway_months == null ? "needs cash and monthly burn" : `${metrics.data.runway_months} months`}
        </p>
        {metrics.data.history.length === 0 ? <Empty>No metrics recorded.</Empty> : (
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground"><tr><th>Metric</th><th>Value</th><th>As of</th><th>Recorded</th></tr></thead>
            <tbody>
              {[...metrics.data.history].reverse().map((m, i) => (
                <tr key={i} className="border-t border-border">
                  <td className="py-2">{NAMES[m.name] ?? m.name}</td><td className="tabular-nums">{show(m.name, m.value)}</td>
                  <td>{day(m.as_of)}</td>
                  <td className="text-muted-foreground">{day(m.recorded_at)}{m.source === "company" && " · from company"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {canWrite && (
          <Form submit="Record metric" className="mt-4" onSubmit={async (v) => { await api(`/companies/${companyId}/metrics`, "POST", v); metrics.reload(); }}>
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="Metric"><Select name="name">{Object.entries(NAMES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
              <Field label="Value"><Input name="value" type="number" min="0" step="any" required /></Field>
              <Field label="As of"><Input name="as_of" type="date" min="1970-01-01" required /></Field>
            </div>
          </Form>
        )}
        {canWrite && <ReportLink companyId={companyId} />}
      </Card>
      <Card title="Our investment">
        <div className="mb-4 grid grid-cols-3 gap-2">
          <Stat label="MOIC" value={multiple(performance.moic)} />
          <Stat label="DPI" value={multiple(performance.dpi)} />
          <Stat label="Gross IRR" value={percent(performance.irr)} />
        </div>
        <ErrorNote message={removal.error} />
        {flows.length === 0 ? <Empty>No cash flows booked.</Empty> : (
          <ul className="divide-y divide-border text-sm">
            {flows.map((f) => (
              <li key={f.id} className="flex items-center justify-between gap-2 py-2">
                <span className="capitalize">{f.kind} · {day(f.on_date)}</span>
                <span className="ml-auto tabular-nums">{money(f.amount)}</span>
                {isAdmin && (
                  <Button variant="danger" disabled={removal.busy} aria-label={`Remove ${f.kind} of ${day(f.on_date)}`} onClick={() => {
                    if (!window.confirm(`Remove the ${f.kind} of ${money(f.amount)} on ${day(f.on_date)}?`)) return;
                    removal.run(async () => {
                      await api(`/companies/${companyId}/cashflows/${f.id}`, "DELETE");
                      cash.reload();
                    });
                  }}>Remove</Button>
                )}
              </li>
            ))}
          </ul>
        )}
        {isAdmin && (
          <Form submit="Book" className="mt-4" onSubmit={async (v) => { await api(`/companies/${companyId}/cashflows`, "POST", v); cash.reload(); }}>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Type">
                <Select name="kind"><option value="investment">Investment</option><option value="distribution">Distribution</option><option value="valuation">Current value of our stake</option></Select>
              </Field>
              <Field label="Amount (USD)"><Input name="amount" type="number" min="0" step="any" required /></Field>
              <Field label="Date"><Input name="on_date" type="date" min="1970-01-01" required /></Field>
              <Field label="Reference (stops double booking)"><Input name="reference" maxLength={80} /></Field>
            </div>
          </Form>
        )}
      </Card>
    </div>
  );
}
