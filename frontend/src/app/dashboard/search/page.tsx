"use client";

import Link from "next/link";
import { useState } from "react";
import { Copilot } from "@/components/copilot";
import { Button, ErrorNote, Field, Input, PageHeader, Select, Table, useAction } from "@/components/ui";
import { api, useData } from "@/lib/api";

type Hit = { chunk_id: string; company_id: string; filename: string; page: number | null; text: string };
type Company = { id: string; name: string };

export default function Search() {
  const { data: companies } = useData<Company[]>("/companies?limit=500");
  const [companyId, setCompanyId] = useState("");
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<Hit[]>();
  const { busy, error, run } = useAction();
  const name = (id: string) => companies?.find((c) => c.id === id)?.name ?? "Open company";

  async function find(event: React.FormEvent) {
    event.preventDefault();
    await run(async () => {
      const reply = await api<{ results: Hit[] }>("/search", "POST", { query, company_id: companyId || undefined });
      setHits(reply.results);
    });
  }

  return (
    <>
      <PageHeader title="Search" subtitle="Find passages in your data rooms, or ask a question and get an answer with its sources." />
      <form onSubmit={find} className="flex flex-wrap items-end gap-3">
        <Field label="Words to find" className="min-w-0 flex-1 sm:max-w-md">
          <Input type="search" required minLength={2} maxLength={1000} value={query} onChange={(e) => setQuery(e.target.value)} />
        </Field>
        <Field label="Company" className="w-full sm:w-56">
          <Select value={companyId} onChange={(e) => { setCompanyId(e.target.value); setHits(undefined); }}>
            <option value="">All companies</option>
            {companies?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </Field>
        <Button type="submit" disabled={busy}>{busy ? "Searching…" : "Search"}</Button>
      </form>
      <ErrorNote message={error} />
      <Table label="Matching passages" head={["Passage", "Company", "File"]}
        empty={!hits ? "Search to see matching passages." : hits.length === 0 ? "No passage matches. Try fewer or different words." : undefined}>
        {hits?.map((hit) => (
          <tr key={hit.chunk_id} className="align-top">
            <td className="min-w-64 font-serif">{/^[a-z]/.test(hit.text) && "…"}{hit.text.length > 320 ? `${hit.text.slice(0, 320)}…` : hit.text}</td>
            <td><Link href={`/dashboard/companies/${hit.company_id}`} className="text-primary underline">{name(hit.company_id)}</Link></td>
            <td className="text-muted-foreground">{hit.filename}{hit.page ? `, p. ${hit.page}` : ""}</td>
          </tr>
        ))}
      </Table>
      {hits && hits.length === 10 && <p className="text-xs text-muted-foreground">Showing the 10 closest matches.</p>}
      <Copilot key={companyId} companyId={companyId || undefined} />
    </>
  );
}
