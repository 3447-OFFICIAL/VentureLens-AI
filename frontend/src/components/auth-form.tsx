"use client";

import Link from "next/link";
import { useState } from "react";
import { ErrorNote, Field, Form, Input } from "@/components/ui";
import { api, useData } from "@/lib/api";

export function AuthForm({ mode, notice }: { mode: "login" | "signup"; notice?: string }) {
  const signup = mode === "signup";
  const [needsCode, setNeedsCode] = useState(false);
  const { data: config } = useData<{ email: boolean; sso: string | null }>("/auth/config");

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-sm flex-col justify-center p-6">
      <h1 className="mb-6 text-2xl font-semibold">{signup ? "Create your firm" : "Sign in to VentureLens"}</h1>
      <ErrorNote message={notice} />
      {!signup && config?.sso && (
        // A plain link: the browser must follow the redirect to the provider itself.
        // eslint-disable-next-line @next/next/no-html-link-for-pages
        <a href="/api/v1/auth/sso/start" className="mt-3 mb-4 rounded-md border border-border px-3 py-2 text-center text-sm font-medium hover:bg-accent">
          Continue with {config.sso}
        </a>
      )}
      {/* Returning early keeps what was typed, ready for the second step. */}
      <Form submit={signup ? "Create account" : "Sign in"} keepValues onSubmit={async (v) => {
        try {
          await api(`/auth/${mode}`, "POST", v);
        } catch (error) {
          if ((error as Error).message !== "mfa_required") throw error;
          setNeedsCode(true);
          return;
        }
        window.location.assign("/dashboard");
      }}>
        {signup && (
          <>
            <Field label="Your name"><Input name="full_name" autoComplete="name" required maxLength={120} /></Field>
            <Field label="Firm name"><Input name="firm_name" autoComplete="organization" required maxLength={120} /></Field>
          </>
        )}
        <Field label="Work email"><Input name="email" type="email" autoComplete="email" required /></Field>
        <Field label={signup ? "Password (10 characters or more)" : "Password"}>
          <Input name="password" type="password" autoComplete={signup ? "new-password" : "current-password"} minLength={signup ? 10 : undefined} required />
        </Field>
        {needsCode && (
          <Field label="Code from your authenticator app, or a recovery code">
            <Input name="code" autoComplete="one-time-code" autoFocus required />
          </Field>
        )}
      </Form>
      {signup && (
        <p className="mt-3 text-xs text-muted-foreground">
          By creating an account you accept the <Link href="/terms" className="underline">terms of use</Link>.
          The <Link href="/privacy" className="underline">privacy notice</Link> says what we do with your data.
        </p>
      )}
      <p className="mt-4 text-sm text-muted-foreground">
        {signup ? <Link href="/login" className="underline">Already have an account? Sign in</Link> : <Link href="/signup" className="underline">New here? Create your firm</Link>}
      </p>
      {!signup && (
        <p className="mt-2 text-sm text-muted-foreground">
          {config?.email ? <Link href="/forgot" className="underline">Forgot your password?</Link> : "Forgot your password? Ask your firm’s admin for a link."}
        </p>
      )}
    </main>
  );
}
