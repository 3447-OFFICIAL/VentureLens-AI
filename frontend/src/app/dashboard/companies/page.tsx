"use client";

import Link from "next/link";
import { useState } from "react";
import { useMe } from "@/components/me";
import { Card, Empty, Field, Form, Input, Loading, PageHeader, TextArea } from "@/components/ui";
import { api, useData } from "@/lib/api";
import type { Company } from "@/lib/types";

export default function Companies() {
  const { canWrite } = useMe();
  const [query, setQuery] = useState("");
  const { data, error, reload } = useData<Company[]>(`/companies?q=${encodeURIComponent(query)}`);

  return (
    <>
      <PageHeader title="Companies" subtitle="Every company your firm is looking at or has backed." />
      <div className="grid gap-6 xl:grid-cols-[1fr_20rem]">
        <Card>
          <Input type="search" aria-label="Search companies" placeholder="Search by name" value={query} onChange={(e) => setQuery(e.target.value)} />
          {!data ? <Loading error={error} /> : data.length === 0 ? <Empty>No companies found.</Empty> : (
            <ul className="mt-3 divide-y divide-border">
              {data.map((company) => (
                <li key={company.id}>
                  <Link href={`/dashboard/companies/${company.id}`} className="block rounded-md px-2 py-3 hover:bg-accent">
                    <span className="font-medium">{company.name}</span>
                    <span className="ml-2 text-xs text-muted-foreground">{[company.sector, company.stage].filter(Boolean).join(" · ")}</span>
                    {company.description && <span className="block truncate text-sm text-muted-foreground">{company.description}</span>}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
        {canWrite && (
          <Card title="Add a company">
            <Form submit="Add company" onSubmit={async (v) => { await api("/companies", "POST", v); reload(); }}>
              <Field label="Name"><Input name="name" required maxLength={160} /></Field>
              <Field label="Sector"><Input name="sector" maxLength={80} /></Field>
              <Field label="Stage"><Input name="stage" defaultValue="Seed" required maxLength={40} /></Field>
              <Field label="Website"><Input name="website" type="url" placeholder="https://" /></Field>
              <Field label="Description"><TextArea name="description" maxLength={4000} /></Field>
            </Form>
          </Card>
        )}
      </div>
    </>
  );
}
