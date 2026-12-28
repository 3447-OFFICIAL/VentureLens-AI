"use client";

import { useState } from "react";
import { useMe } from "@/components/me";
import { Button, Card, ErrorNote, Field, Form, Input, Loading, PageHeader, Select, useAction } from "@/components/ui";
import { api, useData } from "@/lib/api";
import type { Member } from "@/lib/types";

type Thesis = { sectors: string[]; stages: string[]; min_check: number | null; max_check: number | null; quorum: number };
type Entry = { seq: number; at: string; actor: string; action: string; resource: string };
const rank = (role: string) => ["viewer", "member", "admin", "owner"].indexOf(role);
const list = (value = "") => value.split(",").map((s) => s.trim()).filter(Boolean);

function Security() {
  const { data, error, reload } = useData<{ require_mfa: boolean }>("/firm/security");
  const action = useAction();
  return (
    <Card title="Security">
      <ErrorNote message={action.error} />
      {!data ? <Loading error={error} /> : (
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-1" checked={data.require_mfa} disabled={action.busy} onChange={async (e) => {
            const require_mfa = e.target.checked;
            await action.run(() => api("/firm/security", "PUT", { require_mfa }));
            reload();
          }} />
          <span>Require two-factor sign-in for everyone signing in with a password
            <span className="block text-xs text-muted-foreground">With single sign-on, set this rule at your provider.</span></span>
        </label>
      )}
    </Card>
  );
}

type Token = { id: string; name: string; created_by: string; last_used_at: string | null };

function Tokens() {
  const tokens = useData<Token[]>("/firm/tokens");
  const action = useAction();
  const [created, setCreated] = useState<string>();
  return (
    <Card title="API tokens">
      <p className="mb-3 text-sm text-muted-foreground">For mail rules, schedulers and other programs. A token works with member rights.</p>
      <ErrorNote message={action.error} />
      {!tokens.data ? <Loading error={tokens.error} /> : (
        <ul className="divide-y divide-border text-sm">
          {tokens.data.map((t) => (
            <li key={t.id} className="flex items-center justify-between gap-2 py-2">
              <span>{t.name} <span className="text-xs text-muted-foreground">
                {t.created_by} · {t.last_used_at ? `last used ${new Date(t.last_used_at).toLocaleDateString()}` : "never used"}</span></span>
              <Button variant="danger" onClick={async () => {
                if (!window.confirm(`Revoke ${t.name}? Programs using it will stop working.`)) return;
                await action.run(() => api(`/firm/tokens/${t.id}`, "DELETE"));
                tokens.reload();
              }}>Revoke</Button>
            </li>
          ))}
        </ul>
      )}
      <Form submit="Create token" className="mt-4" onSubmit={async (v) => {
        setCreated((await api<{ token: string }>("/firm/tokens", "POST", v)).token);
        tokens.reload();
      }}>
        <Field label="Token name"><Input name="name" required maxLength={80} /></Field>
      </Form>
      {created && (
        <div role="status" className="mt-3">
          <Field label="New token (shown once)"><Input readOnly value={created} onFocus={(e) => e.target.select()} /></Field>
        </div>
      )}
    </Card>
  );
}

type Connection = { provider: string; connected: boolean; last_synced_at: string | null };
const CRM: Record<string, string> = { hubspot: "HubSpot", affinity: "Affinity" };

function Integrations({ isAdmin }: { isAdmin: boolean }) {
  const list = useData<Connection[]>("/integrations");
  const action = useAction();
  const [note, setNote] = useState("");
  return (
    <Card title="CRM import">
      <p className="mb-3 text-sm text-muted-foreground">Adds companies your CRM has and VentureLens does not. Nothing is overwritten or sent back.</p>
      <ErrorNote message={action.error} />
      <p role="status" className="text-sm">{note}</p>
      {!list.data ? <Loading error={list.error} /> : list.data.map((c) => (
        <div key={c.provider} className="border-t border-border py-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span>{CRM[c.provider]} <span className="text-xs text-muted-foreground">
              {!c.connected ? "not connected" : c.last_synced_at ? `last imported ${new Date(c.last_synced_at).toLocaleString()}` : "connected"}</span></span>
            {c.connected && (
              <span className="flex gap-2">
                <Button variant="ghost" disabled={action.busy} onClick={() => action.run(async () => {
                  setNote("Importing…");
                  try {
                    const r = await api<{ created: number; skipped: number }>(`/integrations/${c.provider}/sync`, "POST");
                    setNote(`Added ${r.created} companies from ${CRM[c.provider]}; ${r.skipped} were already here or had no name.`);
                    list.reload();
                  } catch (error) {
                    setNote("");
                    throw error;
                  }
                })}>Import now</Button>
                {isAdmin && (
                  <Button variant="danger" onClick={async () => {
                    if (!window.confirm(`Disconnect ${CRM[c.provider]}? Its stored token is deleted. Imported companies stay.`)) return;
                    await action.run(() => api(`/integrations/${c.provider}`, "DELETE"));
                    list.reload();
                  }}>Disconnect</Button>
                )}
              </span>
            )}
          </div>
          {isAdmin && !c.connected && (
            <Form submit={`Connect ${CRM[c.provider]}`} className="mt-2" onSubmit={async (v) => {
              await api(`/integrations/${c.provider}`, "PUT", v);
              list.reload();
            }}>
              <Field label={`${CRM[c.provider]} access token`}><Input name="token" type="password" autoComplete="off" required minLength={8} /></Field>
            </Form>
          )}
        </div>
      ))}
    </Card>
  );
}

const VERB: Record<string, string> = { create: "added", update: "changed", delete: "removed" };
const noun = (resource: string) =>
  resource === "analyses" ? "analysis" : resource.replaceAll("_", " ").replace(/ies$/, "y").replace(/s$/, "");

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
        <ul tabIndex={0} aria-label="Audit entries" className="max-h-80 divide-y divide-border overflow-y-auto text-xs">
          {data.map((e) => <li key={e.seq} className="py-2">#{e.seq} · {new Date(e.at).toLocaleString()} · {e.actor} {VERB[e.action] ?? e.action} {/^[aeio]/.test(noun(e.resource)) ? "an" : "a"} {noun(e.resource)}</li>)}
        </ul>
      )}
    </Card>
  );
}

export default function Settings() {
  const { isAdmin, canWrite, id, role } = useMe();
  const thesis = useData<Thesis>("/firm/thesis");
  const members = useData<Member[]>("/firm/members");
  const action = useAction();
  const [link, setLink] = useState<{ note: string; url: string }>();
  const share = (note: string, path: string) => setLink({ note, url: `${window.location.origin}${path}` });

  return (
    <>
      <PageHeader title="Settings" subtitle="Your fund thesis, team and audit trail." />
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Fund thesis">
          {!thesis.data ? <Loading error={thesis.error} /> : (
            <Form submit="Save thesis" done="Thesis saved." keepValues readOnly={!isAdmin} onSubmit={async (v) => {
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
                <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <span>{m.full_name} <span className="text-xs text-muted-foreground">
                    {m.email}{!(isAdmin && rank(m.role) < rank(role) && m.id !== id) && ` · ${m.role}`}</span></span>
                  {isAdmin && rank(m.role) < rank(role) && m.id !== id && (
                    <span className="flex flex-wrap justify-end gap-2">
                      <Select aria-label={`Role of ${m.full_name}`} value={m.role} disabled={action.busy} className="!w-32"
                        onChange={async (e) => {
                          const next = e.target.value;
                          if (next === "admin" && role !== "owner"
                            && !window.confirm(`Make ${m.full_name} an admin? Only the owner can undo this.`)) return;
                          await action.run(() => api(`/firm/members/${m.id}`, "PATCH", { role: next }));
                          members.reload();
                        }}>
                        <option value="viewer">Viewer</option><option value="member">Member</option><option value="admin">Admin</option>
                      </Select>
                      <Button variant="ghost" onClick={() => action.run(async () => {
                        const r = await api<{ path: string }>(`/firm/members/${m.id}/reset-link`, "POST");
                        share(`Password link for ${m.email}`, r.path);
                      })}>Password link</Button>
                      <Button variant="ghost" onClick={async () => {
                        if (!window.confirm(`Turn off two-factor sign-in for ${m.full_name}? Only do this if they lost their device.`)) return;
                        await action.run(() => api(`/firm/members/${m.id}/mfa`, "DELETE"));
                      }}>Reset 2FA</Button>
                      <Button variant="danger" onClick={async () => {
                        if (!window.confirm(`Remove ${m.full_name}?`)) return;
                        await action.run(() => api(`/firm/members/${m.id}`, "DELETE"));
                        members.reload();
                      }}>Remove</Button>
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
          {isAdmin && (
            <Form submit="Add member" className="mt-4" onSubmit={async (v) => {
              const added = await api<{ invite_path: string; emailed: boolean }>("/firm/members", "POST", v);
              share(added.emailed ? `Invitation emailed to ${v.email}. Link` : `Send this link to ${v.email}`, added.invite_path);
              members.reload();
            }}>
              <div className="grid gap-3 sm:grid-cols-3">
                <Field label="Name"><Input name="full_name" required maxLength={120} /></Field>
                <Field label="Email"><Input name="email" type="email" required /></Field>
                <Field label="Role"><Select name="role" defaultValue="member"><option value="viewer">Viewer</option><option value="member">Member</option><option value="admin">Admin</option></Select></Field>
              </div>
            </Form>
          )}
          {link && (
            <div role="status" className="mt-3 space-y-1">
              <Field label={`${link.note} (shown once, works once)`}>
                <Input readOnly value={link.url} onFocus={(e) => e.target.select()} />
              </Field>
            </div>
          )}
        </Card>
        {isAdmin && <Security />}
        {canWrite && <Integrations isAdmin={isAdmin} />}
        {isAdmin && <Tokens />}
        {isAdmin && <Audit />}
      </div>
    </>
  );
}
