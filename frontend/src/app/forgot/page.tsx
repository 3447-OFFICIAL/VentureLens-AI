"use client";

import Link from "next/link";
import { useState } from "react";
import { Field, Form, Input } from "@/components/ui";
import { api } from "@/lib/api";

export default function Forgot() {
  const [sent, setSent] = useState(false);
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-sm flex-col justify-center p-6">
      <h1 className="mb-6 text-2xl font-semibold">Reset your password</h1>
      {sent ? (
        <p role="status">If that email has an account, a link is on its way. It works for one hour.</p>
      ) : (
        <Form submit="Send link" onSubmit={async (v) => { await api("/auth/forgot", "POST", v); setSent(true); }}>
          <Field label="Work email"><Input name="email" type="email" autoComplete="email" required /></Field>
        </Form>
      )}
      <Link href="/login" className="mt-4 text-sm text-muted-foreground underline">Back to sign in</Link>
    </main>
  );
}
