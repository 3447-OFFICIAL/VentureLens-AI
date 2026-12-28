"use client";

import { useMe } from "@/components/me";
import { Badge, Button, Card, Empty, ErrorNote, Field, Form, Input, Loading, Select, useAction } from "@/components/ui";
import { api, useData } from "@/lib/api";
import type { Item, Member } from "@/lib/types";

const STATUSES = ["Open", "In review", "Passed", "Flagged", "Waived"];
const SEVERITIES = ["Low", "Medium", "High", "Critical"];

export function Diligence({ companyId }: { companyId: string }) {
  const { canWrite } = useMe();
  const { data, error, reload } = useData<Item[]>(`/companies/${companyId}/diligence`);
  const { data: members } = useData<Member[]>("/firm/members");
  const action = useAction();

  async function change(item: Item, patch: Record<string, unknown>) {
    await action.run(() => api(`/diligence/${item.id}`, "PATCH", { ...patch, version: item.version }));
    reload();
  }

  return (
    <Card title="Diligence checklist" actions={canWrite && (
      <Button variant="ghost" disabled={action.busy} onClick={async () => { await action.run(() => api(`/companies/${companyId}/diligence/template`, "POST")); reload(); }}>
        Add standard checklist
      </Button>
    )}>
      <ErrorNote message={action.error} />
      {!data ? <Loading error={error} /> : data.length === 0 ? <Empty>No diligence items yet.</Empty> : (
        <ul className="divide-y divide-border">
          {data.map((item) => (
            <li key={item.id} className="grid items-center gap-2 py-3 text-sm md:grid-cols-[1fr_9rem_10rem_auto]">
              <div>
                <p className="font-medium">{item.title}</p>
                <p className="text-xs text-muted-foreground">
                  {item.category} · <Badge tone={item.severity === "Critical" ? "bad" : item.severity === "High" ? "warn" : "neutral"}>{item.severity}</Badge>
                </p>
              </div>
              <Select aria-label={`Status of ${item.title}`} value={item.status} disabled={!canWrite} onChange={(e) => change(item, { status: e.target.value })}>
                {STATUSES.map((s) => <option key={s}>{s}</option>)}
              </Select>
              <Select aria-label={`Owner of ${item.title}`} value={item.assignee_id ?? ""} disabled={!canWrite} onChange={(e) => change(item, { assignee_id: e.target.value || null })}>
                <option value="">Unassigned</option>
                {members?.map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}
              </Select>
              {canWrite && (
                <Button variant="danger" className="justify-self-start" disabled={action.busy} aria-label={`Remove ${item.title}`} onClick={async () => {
                  if (!window.confirm(`Remove "${item.title}" from the checklist?`)) return;
                  await action.run(() => api(`/diligence/${item.id}`, "DELETE"));
                  reload();
                }}>Remove</Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {canWrite && (
        <details className="mt-4">
          <summary className="cursor-pointer text-sm text-muted-foreground">Add an item</summary>
          <Form submit="Add item" className="mt-3" onSubmit={async (v) => { await api(`/companies/${companyId}/diligence`, "POST", v); reload(); }}>
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="Category"><Input name="category" required maxLength={40} /></Field>
              <Field label="What to check"><Input name="title" required maxLength={300} /></Field>
              <Field label="Severity">
                <Select name="severity" defaultValue="Medium">{SEVERITIES.map((s) => <option key={s}>{s}</option>)}</Select>
              </Field>
            </div>
          </Form>
        </details>
      )}
    </Card>
  );
}
