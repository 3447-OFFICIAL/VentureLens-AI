"use client";

import { useState } from "react";
import { useMe } from "@/components/me";
import { Button, Card, ErrorNote, Field, Form, Input, Loading, PageHeader, Select, useAction } from "@/components/ui";
import { api, useData } from "@/lib/api";
import type { Member } from "@/lib/types";

type Thesis = { sectors: string[]; stages: string[]; min_check: number | null; max_check: number | null; quorum: number };
type Entry = { seq: number; at: string; actor: string; action: string; resource: string };
const list = (value = "") => value.split(",").map((s) => s.trim()).filter(Boolean);

function Audit() {
  const { data, error } = useData<Entry[]>("/firm/audit");
  const [result, setResult] = useState("");
  const action = useAction();
  return (
    <Card title="Audit trail" actions={
      <Button variant="ghost" onClick={() => action.run(async () => {
        const check = await api<{ intact: boolean; entries: number; broken_at: number | null; head_hash: string }>("/firm/audit/verify");
        setResult(check.intact ? `Intact: ${check.entries} entries. Head ${check.head_hash.slice(0, 16)}` : `Broken at entry ${check.broken_at}.`);
      })}>Verify integrity</Button>
    }>
      <ErrorNote message={action.error} />
      <p role="status" className="mb-2 text-sm">{result}</p>
      {!data ? <Loading error={error} /> : (
        <ul className="max-h-80 divide-y divide-border overflow-y-auto text-xs">
          {data.map((e) => <li key={e.seq} className="py-2">#{e.seq} · {new Date(e.at).toLocaleString()} · {e.actor} · {e.action} {e.resource.replaceAll("_", " ")}</li>)}
        </ul>
      )}
    </Card>
  );
}

export default function Settings() {
  const { isAdmin, id } = useMe();
  const thesis = useData<Thesis>("/firm/thesis");
  const members = useData<Member[]>("/firm/members");
  const action = useAction();
  const [password, setPassword] = useState("");

  return (
    <>
      <PageHeader title="Settings" subtitle="Your fund thesis, team and audit trail." />
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Fund thesis">
          {!thesis.data ? <Loading error={thesis.error} /> : (
            <Form key={JSON.stringify(thesis.data)} submit="Save thesis" onSubmit={async (v) => {
              if (!isAdmin) throw new Error("Only admins can change the thesis.");
              await api("/firm/thesis", "PUT", { ...v, sectors: list(v.sectors), stages: list(v.stages) });
              thesis.reload();
            }}>
              <Field label="Sectors (comma separated)"><Input name="sectors" defaultValue={thesis.data.sectors.join(", ")} disabled={!isAdmin} /></Field>
              <Field label="Stages (comma separated)"><Input name="stages" defaultValue={thesis.data.stages.join(", ")} disabled={!isAdmin} /></Field>
              <div className="grid gap-3 sm:grid-cols-3">
                <Field label="Smallest cheque"><Input name="min_check" type="number" min="0" defaultValue={thesis.data.min_check ?? ""} disabled={!isAdmin} /></Field>
                <Field label="Largest cheque"><Input name="max_check" type="number" min="0" defaultValue={thesis.data.max_check ?? ""} disabled={!isAdmin} /></Field>
                <Field label="IC quorum"><Input name="quorum" type="number" min="1" max="25" defaultValue={thesis.data.quorum} disabled={!isAdmin} /></Field>
              </div>
            </Form>
          )}
        </Card>
        <Card title="Team">
          <ErrorNote message={action.error} />
          {!members.data ? <Loading error={members.error} /> : (
            <ul className="divide-y divide-border text-sm">
              {members.data.map((m) => (
                <li key={m.id} className="flex items-center justify-between gap-2 py-2">
                  <span>{m.full_name} <span className="text-xs text-muted-foreground">{m.email} · {m.role}</span></span>
                  {isAdmin && m.role !== "owner" && m.id !== id && (
                    <Button variant="danger" onClick={async () => {
                      if (!window.confirm(`Remove ${m.full_name}?`)) return;
                      await action.run(() => api(`/firm/members/${m.id}`, "DELETE"));
                      members.reload();
                    }}>Remove</Button>
                  )}
                </li>
              ))}
            </ul>
          )}
          {isAdmin && (
            <Form submit="Add member" className="mt-4" onSubmit={async (v) => {
              const added = await api<{ temporary_password: string }>("/firm/members", "POST", v);
              setPassword(`Temporary password for ${v.email}: ${added.temporary_password} (shown once)`);
              members.reload();
            }}>
              <div className="grid gap-3 sm:grid-cols-3">
                <Field label="Name"><Input name="full_name" required maxLength={120} /></Field>
                <Field label="Email"><Input name="email" type="email" required /></Field>
                <Field label="Role"><Select name="role" defaultValue="member"><option value="viewer">Viewer</option><option value="member">Member</option><option value="admin">Admin</option></Select></Field>
              </div>
            </Form>
          )}
          {password && <p role="status" className="mt-2 rounded-md border border-amber-900 p-2 text-sm break-all">{password}</p>}
        </Card>
        {isAdmin && <Audit />}
      </div>
    </>
  );
}
