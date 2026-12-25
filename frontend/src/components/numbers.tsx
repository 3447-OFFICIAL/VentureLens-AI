"use client";

import { useMe } from "@/components/me";
import { Card, Empty, Field, Form, Input, Loading, Select, Stat } from "@/components/ui";
import { api, useData } from "@/lib/api";
import { day, money, multiple, percent } from "@/lib/format";
import type { CashFlows, Metrics } from "@/lib/types";

const NAMES: Record<string, string> = { arr: "ARR", monthly_burn: "Monthly burn", cash: "Cash", gross_margin: "Gross margin (%)", headcount: "Headcount" };
const show = (name: string, value: number) => (name === "headcount" || name === "gross_margin" ? value.toLocaleString("en-US") : money(value));

export function Numbers({ companyId }: { companyId: string }) {
  const { canWrite, isAdmin } = useMe();
  const metrics = useData<Metrics>(`/companies/${companyId}/metrics`);
  const cash = useData<CashFlows>(`/companies/${companyId}/cashflows`);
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
                  <td>{day(m.as_of)}</td><td className="text-muted-foreground">{day(m.recorded_at)}</td>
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
              <Field label="As of"><Input name="as_of" type="date" required /></Field>
            </div>
          </Form>
        )}
      </Card>
      <Card title="Our investment">
        <div className="mb-4 grid grid-cols-3 gap-2">
          <Stat label="MOIC" value={multiple(performance.moic)} />
          <Stat label="DPI" value={multiple(performance.dpi)} />
          <Stat label="Gross IRR" value={percent(performance.irr)} />
        </div>
        {flows.length === 0 ? <Empty>No cash flows booked.</Empty> : (
          <ul className="divide-y divide-border text-sm">
            {flows.map((f) => (
              <li key={f.id} className="flex justify-between py-2">
                <span className="capitalize">{f.kind} · {day(f.on_date)}</span><span className="tabular-nums">{money(f.amount)}</span>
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
              <Field label="Date"><Input name="on_date" type="date" required /></Field>
              <Field label="Reference (stops double booking)"><Input name="reference" maxLength={80} /></Field>
            </div>
          </Form>
        )}
      </Card>
    </div>
  );
}
