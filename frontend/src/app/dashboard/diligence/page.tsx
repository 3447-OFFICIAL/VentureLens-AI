"use client";

import Link from "next/link";
import { useState } from "react";
import { Badge, Field, Input, Loading, PageHeader, Pager, Select, Table } from "@/components/ui";
import { useData } from "@/lib/api";

type Item = { id: string; company_id: string; company_name: string; category: string; title: string; status: string; severity: string };
const PAGE = 50;

export default function DiligenceQueue() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(0);
  const { data, error } = useData<Item[]>(
    `/diligence?limit=${PAGE + 1}&offset=${page * PAGE}&q=${encodeURIComponent(q)}${status && `&status=${encodeURIComponent(status)}`}`);

  return (
    <>
      <PageHeader title="Diligence" subtitle="Checklist items across every company, most severe first." />
      <div className="flex flex-wrap gap-3">
        <Field label="Search items or companies" className="min-w-0 flex-1 sm:max-w-xs">
          <Input type="search" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} />
        </Field>
        <Field label="Status" className="sm:w-48">
          <Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(0); }}>
            <option value="">All unfinished</option>
            {["Open", "In review", "Flagged", "Passed", "Waived"].map((s) => <option key={s}>{s}</option>)}
          </Select>
        </Field>
      </div>
      {!data ? <Loading error={error} /> : (
        <Table label="Diligence items" head={["Item", "Company", "Area", "Severity", "Status"]}
          empty={data.length === 0 ? "No matching items. Start a checklist from a company's Diligence tab." : undefined}>
          {data.slice(0, PAGE).map((item) => (
            <tr key={item.id}>
              <td className="min-w-52">{item.title}</td>
              <td><Link href={`/dashboard/companies/${item.company_id}#diligence`} className="text-primary underline">{item.company_name}</Link></td>
              <td>{item.category}</td>
              <td><Badge tone={item.severity === "Critical" ? "bad" : item.severity === "High" ? "warn" : "neutral"}>{item.severity}</Badge></td>
              <td className="whitespace-nowrap">{item.status}</td>
            </tr>
          ))}
        </Table>
      )}
      <Pager label="diligence items" page={page} more={(data?.length ?? 0) > PAGE} onChange={setPage} />
    </>
  );
}
