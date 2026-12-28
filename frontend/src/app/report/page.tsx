"use client";

import { useEffect, useState } from "react";
import { ErrorNote, Field, Form, Input, Loading } from "@/components/ui";
import { api } from "@/lib/api";

const FIELDS = [
  ["arr", "Annual recurring revenue (USD)"],
  ["monthly_burn", "Monthly burn (USD)"],
  ["cash", "Cash in the bank (USD)"],
  ["gross_margin", "Gross margin (%)"],
  ["headcount", "Headcount"],
];

export default function Report() {
  const [link, setLink] = useState<{ token: string; company: string; firm: string }>();
  const [error, setError] = useState<string>();
  const [sent, setSent] = useState(false);

  useEffect(() => {
    // The token is after "#", which browsers never send to a server on their own.
    const token = new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "";
    const described = token.length < 20
      ? Promise.reject(new Error("This reporting link is incomplete. Ask the firm to send it again."))
      : api<{ company: string; firm: string }>("/report/describe", "POST", { token });
    described
      .then((names) => setLink({ token, ...names }))
      .catch((failure: Error) => setError(failure.message));
  }, []);

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-sm flex-col justify-center p-6">
      {!link ? (error ? <><ErrorNote message={error} /><a href="/privacy" className="mt-3 text-xs underline">Read our privacy notice</a></> : <Loading />) : (
        <>
          <h1 className="mb-1 text-2xl font-semibold">{link.company}</h1>
          <p className="mb-6 text-sm text-muted-foreground">Send your numbers to {link.firm}. Fill in what you have.</p>
          <p role="status" className="mb-3 text-sm">{sent && "Sent. Thank you. To correct a number, send it again with the same date."}</p>
          <Form submit="Send numbers" onSubmit={async ({ as_of, ...rest }) => {
            setSent(false);
            const values = Object.fromEntries(Object.entries(rest).map(([name, value]) => [name, Number(value)]));
            if (Object.keys(values).length === 0) throw new Error("Fill in at least one number.");
            await api("/report", "POST", { token: link.token, as_of, values });
            setSent(true);
          }}>
            <Field label="As of"><Input name="as_of" type="date" required /></Field>
            {FIELDS.map(([name, label]) => (
              <Field key={name} label={label}><Input name={name} type="number" min="0" step="any" /></Field>
            ))}
          </Form>
          <p className="mt-4 text-xs text-muted-foreground">
            The <a href="/privacy" className="underline">privacy notice</a> says what happens to what you send.
          </p>
        </>
      )}
    </main>
  );
}
