"use client";

import { useState } from "react";
import { useMe } from "@/components/me";
import { Card, Field, Form, Input, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";

function TwoFactor({ enabled }: { enabled: boolean }) {
  const [on, setOn] = useState(enabled);
  const [setup, setSetup] = useState<{ secret: string; uri: string }>();
  const [codes, setCodes] = useState<string[]>();

  return (
    <Card title="Two-factor sign-in">
      {codes && (
        <div role="status" className="mb-4 rounded-md border border-warn/50 p-3 text-sm">
          <p>Save these recovery codes now. Each works once, and they are not shown again.</p>
          <ul className="mt-2 grid grid-cols-2 font-mono">{codes.map((c) => <li key={c}>{c}</li>)}</ul>
        </div>
      )}
      {on ? (
        <>
          <p className="mb-3 text-sm">Two-factor sign-in is on.</p>
          <Form submit="Turn off" onSubmit={async (v) => { await api("/auth/mfa/disable", "POST", v); setOn(false); setCodes(undefined); }}>
            <Field label="Your password"><Input name="password" type="password" autoComplete="current-password" required /></Field>
          </Form>
        </>
      ) : setup ? (
        <>
          <p className="text-sm">
            Add this key to your authenticator app, or <a className="underline" href={setup.uri}>open it in the app on this device</a>.
          </p>
          <p className="my-3 font-mono text-sm break-all">{setup.secret}</p>
          <Form submit="Turn on" onSubmit={async (v) => {
            const result = await api<{ recovery_codes: string[] }>("/auth/mfa/enable", "POST", v);
            setCodes(result.recovery_codes);
            setSetup(undefined);
            setOn(true);
          }}>
            <Field label="Code from the app"><Input name="code" inputMode="numeric" autoComplete="one-time-code" required /></Field>
          </Form>
        </>
      ) : (
        <Form submit="Set up" onSubmit={async (v) => setSetup(await api("/auth/mfa/setup", "POST", v))}>
          <p className="text-sm text-muted-foreground">Ask for a code from your phone each time you sign in.</p>
          <Field label="Your password"><Input name="password" type="password" autoComplete="current-password" required /></Field>
        </Form>
      )}
    </Card>
  );
}

/** Permanent: asks for the password again, and for the owner the firm's name too. */
function Erase({ owner, firm }: { owner: boolean; firm: string }) {
  return (
    <Card title={owner ? "Delete the firm" : "Delete my account"}>
      <p className="mb-3 text-sm text-muted-foreground">
        {owner
          ? "Deletes every company, document, analysis and account in this firm, at once and for good."
          : "Removes your name, email and sign-in for good. Your work stays with the firm under “Erased user”; history entries already written keep what they recorded."}
      </p>
      <Form submit={owner ? "Delete the firm and everything in it" : "Delete my account"} onSubmit={async (v) => {
        if (!window.confirm(owner ? `Delete ${firm} and everything in it? This cannot be undone.` : "Delete your account? This cannot be undone.")) return;
        await api(owner ? "/firm/erase" : "/auth/erase", "POST", v);
        window.location.assign("/");
      }}>
        {owner && <Field label={`Type the firm's name: ${firm}`}><Input name="firm_name" autoComplete="off" required /></Field>}
        <Field label="Password to confirm (empty for single sign-on)"><Input name="password" type="password" autoComplete="current-password" /></Field>
      </Form>
    </Card>
  );
}

export default function Account() {
  const { email, mfa_enabled, mfa_setup_required, role, firm } = useMe();
  const [changed, setChanged] = useState(false);
  return (
    <>
      <PageHeader title="Account" subtitle={email} />
      {mfa_setup_required && (
        <p className="rounded-md border border-warn/50 px-3 py-2 text-sm text-warn">
          Your firm requires two-factor sign-in. Turn it on below, then <a href="/dashboard" className="underline">continue</a>.
        </p>
      )}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Password">
          <Form submit="Change password" onSubmit={async (v) => { setChanged(false); await api("/auth/password", "POST", v); setChanged(true); }}>
            <Field label="Current password"><Input name="current_password" type="password" autoComplete="current-password" required /></Field>
            <Field label="New password (10 characters or more)"><Input name="new_password" type="password" autoComplete="new-password" minLength={10} required /></Field>
          </Form>
          <p role="status" className="mt-2 text-sm">{changed && "Password changed. Other devices are signed out and API tokens are revoked."}</p>
        </Card>
        <TwoFactor enabled={mfa_enabled} />
        {!mfa_setup_required && <Erase owner={role === "owner"} firm={firm.name} />}
      </div>
    </>
  );
}
