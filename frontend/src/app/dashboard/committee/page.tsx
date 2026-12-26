"use client";

import Link from "next/link";
import { useState } from "react";
import { Badge, Field, Input, Loading, PageHeader, Pager, Table } from "@/components/ui";
import { useData } from "@/lib/api";
import { money } from "@/lib/format";

type Row = { company_id: string; company_name: string; stage: string; amount: number; quorum: number; votes: number; decision: string; my_vote: string | null };
const PAGE = 50;

export default function CommitteeQueue() {
  const { data, error } = useData<Row[]>("/committee");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  if (!data) return <Loading error={error} />;
  const shown = data.filter((row) => row.company_name.toLowerCase().includes(q.toLowerCase()));

  return (
    <>
      <PageHeader title="Committee" subtitle="Deals at IC or term sheet, and where each vote stands. Open a company to vote." />
      <Field label="Search companies" className="sm:max-w-xs">
        <Input type="search" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} />
      </Field>
      <Table label="Deals waiting on the committee" head={["Company", "Stage", "Amount", "Votes", "Your vote", "Decision"]}
        empty={shown.length === 0 ? "No deals are at IC or term sheet. Move a deal there from the Pipeline." : undefined}>
        {shown.slice(page * PAGE, (page + 1) * PAGE).map((row, i) => (
          <tr key={`${row.company_id}-${i}`}>
            <td><Link href={`/dashboard/companies/${row.company_id}#committee`} className="text-primary underline">{row.company_name}</Link></td>
            <td className="whitespace-nowrap">{row.stage}</td>
            <td className="tabular-nums">{money(row.amount)}</td>
            <td className="whitespace-nowrap tabular-nums">{row.votes} of {row.quorum}</td>
            <td>{row.my_vote ?? <Badge tone="warn">Not cast</Badge>}</td>
            <td><Badge tone={row.decision === "Approved" ? "good" : row.decision === "Rejected" ? "bad" : "neutral"}>{row.decision}</Badge></td>
          </tr>
        ))}
      </Table>
      <Pager label="committee deals" page={page} more={(page + 1) * PAGE < shown.length} onChange={setPage} />
    </>
  );
}
