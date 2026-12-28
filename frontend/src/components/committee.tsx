"use client";

import { useMe } from "@/components/me";
import { Badge, Card, Empty, Field, Form, Input, Loading, Select, TextArea } from "@/components/ui";
import { api, useData } from "@/lib/api";
import type { Committee } from "@/lib/types";

export function CommitteeTab({ companyId }: { companyId: string }) {
  const { canWrite, id } = useMe();
  const { data, error, reload } = useData<Committee>(`/companies/${companyId}/ic`);
  if (!data) return <Loading error={error} />;
  const mine = data.votes.find((v) => v.user_id === id);
  const tone = data.decision === "Approved" ? "good" : data.decision === "Rejected" ? "bad" : "warn";

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card title="Decision" actions={<Badge tone={tone}>{data.decision}</Badge>}>
        <p className="mb-3 text-sm text-muted-foreground">
          Quorum {data.quorum}. Average conviction {data.average_conviction ?? "—"}. A deal can only close once approved.
        </p>
        {data.votes.length === 0 && <Empty>No votes yet.</Empty>}
        <ul className="divide-y divide-border text-sm">
          {data.votes.map((v) => (
            <li key={v.user_id} className="py-2">
              <span className="font-medium">{v.name}</span>: {v.vote} · conviction {v.conviction}/10
              {v.notes && <p className="text-muted-foreground">{v.notes}</p>}
            </li>
          ))}
        </ul>
      </Card>
      {canWrite && (
        <Card title={mine ? "Change your vote" : "Cast your vote"}>
          <Form key={mine?.vote ?? "new"} submit="Save vote" onSubmit={async (v) => { await api(`/companies/${companyId}/ic/vote`, "PUT", v); reload(); }}>
            <Field label="Vote">
              <Select name="vote" defaultValue={mine?.vote ?? ""} required>
                <option value="" disabled>Choose…</option>
                {["YES", "NO", "CONDITIONAL", "ABSTAIN"].map((v) => <option key={v}>{v}</option>)}
              </Select>
            </Field>
            <Field label="Conviction (1 to 10)"><Input name="conviction" type="number" min="1" max="10" defaultValue={mine?.conviction ?? 5} required /></Field>
            <Field label="Reasoning"><TextArea name="notes" defaultValue={mine?.notes ?? ""} maxLength={4000} /></Field>
          </Form>
        </Card>
      )}
    </div>
  );
}
