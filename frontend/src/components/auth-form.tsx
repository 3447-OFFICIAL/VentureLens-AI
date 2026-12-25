"use client";

import Link from "next/link";
import { Field, Form, Input } from "@/components/ui";
import { api } from "@/lib/api";

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const signup = mode === "signup";
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-sm flex-col justify-center p-6">
      <h1 className="mb-6 text-2xl font-semibold">{signup ? "Create your firm" : "Sign in to VentureLens"}</h1>
      <Form submit={signup ? "Create account" : "Sign in"} onSubmit={async (v) => {
        await api(`/auth/${mode}`, "POST", v);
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
      </Form>
      <p className="mt-4 text-sm text-muted-foreground">
        {signup ? <Link href="/login" className="underline">Already have an account? Sign in</Link> : <Link href="/signup" className="underline">New here? Create your firm</Link>}
      </p>
    </main>
  );
}
