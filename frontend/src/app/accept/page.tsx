"use client";

import Link from "next/link";
import { useState } from "react";
import { Field, Form, Input } from "@/components/ui";
import { api } from "@/lib/api";

export default function Accept() {
  const [done, setDone] = useState(false);
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-sm flex-col justify-center p-6">
      <h1 className="mb-6 text-2xl font-semibold">Set your password</h1>
      {done ? (
        <p role="status">Your password is set. <Link href="/login" className="underline">Sign in</Link></p>
      ) : (
        <Form submit="Save password" onSubmit={async (v) => {
          // The token is after "#", which browsers never send to a server on their own.
          const token = new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "";
          await api("/auth/accept", "POST", { token, password: v.password });
          setDone(true);
        }}>
          <Field label="New password (10 characters or more)">
            <Input name="password" type="password" autoComplete="new-password" minLength={10} required />
          </Field>
        </Form>
      )}
    </main>
  );
}
