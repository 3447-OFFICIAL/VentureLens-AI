"use client";

import Link from "next/link";
import { useMe } from "@/components/me";
import { Button, Card, ErrorNote, Field, Form, Input, Loading, PageHeader, Select, useAction } from "@/components/ui";
import { api, useData } from "@/lib/api";
import { money } from "@/lib/format";
import type { Company, Deal } from "@/lib/types";

const STAGES = ["Lead", "Screen", "Diligence", "IC", "Term Sheet", "Closed", "Passed"];

export default function Pipeline() {
  const { canWrite } = useMe();
  const { data: deals, error, reload } = useData<Deal[]>("/deals");
  const { data: companies } = useData<Company[]>("/companies?limit=500");
  const move = useAction();
  if (!deals) return <Loading error={error} />;

  return (
    <>
      <PageHeader title="Pipeline" subtitle="Move a deal by changing its stage. Closing needs committee approval." />
      <ErrorNote message={move.error} />
      {deals.length === 500 && <p role="status" className="text-sm text-warn">Showing the newest 500 deals. Older ones are not listed.</p>}
      <div className="grid grid-cols-[repeat(auto-fill,minmax(13rem,1fr))] items-start gap-3">
        {STAGES.map((stage) => {
          const inStage = deals.filter((d) => d.stage === stage);
          return (
            <section key={stage} aria-label={stage} className="min-w-0 rounded-lg border border-border p-3">
              <h2 className="mb-2 flex justify-between text-sm font-semibold">
                {stage}<span className="text-muted-foreground">{inStage.length}</span>
              </h2>
              <ul className="space-y-2">
                {inStage.map((deal) => (
                  <li key={deal.id} className="space-y-2 rounded-lg border border-border bg-card p-3 text-sm">
                    <Link href={`/dashboard/companies/${deal.company_id}`} className="font-medium hover:underline">{deal.company_name}</Link>
                    <p className="text-muted-foreground">{money(deal.amount)}</p>
                    <Select aria-label={`Stage of ${deal.company_name}`} value={deal.stage} disabled={!canWrite || deal.stage === "Closed"}
                      onChange={async (e) => { await move.run(() => api(`/deals/${deal.id}`, "PATCH", { stage: e.target.value, version: deal.version })); reload(); }}>
                      {STAGES.map((s) => <option key={s}>{s}</option>)}
                    </Select>
                    {canWrite && deal.stage !== "Closed" && (
                      <details>
                        <summary className="cursor-pointer text-muted-foreground">Edit</summary>
                        <Form key={deal.version} submit="Save" className="mt-2" keepValues onSubmit={async (v) => {
                          await api(`/deals/${deal.id}`, "PATCH", { amount: v.amount ?? 0, version: deal.version });
                          reload();
                        }}>
                          <Field label="Cheque (USD)"><Input name="amount" type="number" min="0" step="any" defaultValue={deal.amount} /></Field>
                        </Form>
                        <Button variant="danger" className="mt-2" disabled={move.busy} onClick={async () => {
                          if (!window.confirm(`Remove the deal with ${deal.company_name} from the pipeline?`)) return;
                          await move.run(() => api(`/deals/${deal.id}`, "DELETE"));
                          reload();
                        }}>Remove deal</Button>
                      </details>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </div>
      {canWrite && (
        <Card title="Add a deal" className="max-w-xl">
          <Form submit="Add deal" onSubmit={async (v) => { await api("/deals", "POST", v); reload(); }}>
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="Company">
                <Select name="company_id" required defaultValue="">
                  <option value="" disabled>Choose…</option>
                  {companies?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </Select>
              </Field>
              <Field label="Stage"><Select name="stage">{STAGES.map((s) => <option key={s}>{s}</option>)}</Select></Field>
              <Field label="Cheque (USD)"><Input name="amount" type="number" min="0" step="any" /></Field>
            </div>
          </Form>
        </Card>
      )}
    </>
  );
}
