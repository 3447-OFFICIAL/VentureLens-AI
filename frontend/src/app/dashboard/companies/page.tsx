"use client";

import Link from "next/link";
import { useState } from "react";
import { useMe } from "@/components/me";
import { Button, Card, Empty, ErrorNote, Field, Form, Input, Loading, PageHeader, TextArea, useAction } from "@/components/ui";
import { api, useData } from "@/lib/api";
import type { Company } from "@/lib/types";

const PAGE = 50;

export default function Companies() {
  const { canWrite } = useMe();
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  // One extra row tells us whether another page follows.
  const { data, error, reload } = useData<Company[]>(`/companies?q=${encodeURIComponent(query)}&limit=${PAGE + 1}&offset=${page * PAGE}`);

  const upload = useAction();
  const [imported, setImported] = useState<string>();

  async function importFile(input: HTMLInputElement) {
    const file = input.files?.[0];
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    setImported(undefined);
    await upload.run(async () => {
      const r = await api<{ created: number; skipped: number; errors: string[] }>("/companies/import", "POST", body);
      setImported([`Added ${r.created}, skipped ${r.skipped} already listed.`, ...r.errors].join(" "));
    });
    input.value = "";
    reload();
  }

  return (
    <>
      <PageHeader title="Companies" subtitle="Every company your firm is looking at or has backed."
        actions={<a href="/api/v1/companies/export.csv" className="text-sm underline">Export CSV</a>} />
      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <Card>
          <Input type="search" aria-label="Search companies" placeholder="Search by name" value={query} onChange={(e) => { setQuery(e.target.value); setPage(0); }} />
          {!data ? <Loading error={error} /> : data.length === 0 ? <Empty>No companies found.</Empty> : (
            <ul className="mt-3 divide-y divide-border">
              {data.slice(0, PAGE).map((company) => (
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
          {data && (page > 0 || data.length > PAGE) && (
            <nav aria-label="Pages of companies" className="mt-4 flex items-center justify-between gap-3">
              <Button variant="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button>
              <span className="text-sm text-muted-foreground">Page {page + 1}</span>
              <Button variant="ghost" disabled={data.length <= PAGE} onClick={() => setPage(page + 1)}>Next</Button>
            </nav>
          )}
        </Card>
        {canWrite && (
          <div className="space-y-6">
          <Card title="Add a company">
            <Form submit="Add company" onSubmit={async (v) => { await api("/companies", "POST", v); reload(); }}>
              <Field label="Name"><Input name="name" required maxLength={160} /></Field>
              <Field label="Sector"><Input name="sector" maxLength={80} /></Field>
              <Field label="Stage"><Input name="stage" defaultValue="Seed" required maxLength={40} /></Field>
              <Field label="Website"><Input name="website" type="url" placeholder="https://" /></Field>
              <Field label="Description"><TextArea name="description" maxLength={4000} /></Field>
            </Form>
          </Card>
          <Card title="Import a spreadsheet">
            <Field label="CSV with a name column; website, sector, stage and description are optional">
              <Input type="file" accept=".csv" disabled={upload.busy} onChange={(e) => importFile(e.target)} />
            </Field>
            <p role="status" className="mt-2 text-sm">{imported}</p>
            <ErrorNote message={upload.error} />
          </Card>
          </div>
        )}
      </div>
    </>
  );
}
