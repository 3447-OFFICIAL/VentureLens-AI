"use client";

import Link from "next/link";
import { useState } from "react";
import { Card, Empty, Loading, PageHeader, Pager } from "@/components/ui";
import { useData } from "@/lib/api";
import { day } from "@/lib/format";
import type { AnalysisSummary } from "@/lib/types";

const PAGE = 50;

export default function Memos() {
  const [page, setPage] = useState(0);
  const { data, error } = useData<AnalysisSummary[]>(`/analyses?limit=${PAGE + 1}&offset=${page * PAGE}`);
  return (
    <>
      <PageHeader title="Memos" subtitle="Every analysis is kept as it was written, so past decisions can be checked." />
      <Card>
        {!data ? <Loading error={error} /> : data.length === 0 ? <Empty>Run an analysis from a company page.</Empty> : (
          <ul className="divide-y divide-border">
            {data.slice(0, PAGE).map((a) => (
              <li key={a.id}>
                <Link href={`/dashboard/memos/${a.id}`} className="flex justify-between gap-3 rounded-md px-2 py-3 text-sm hover:bg-accent">
                  <span><span className="font-medium">{a.company_name}</span> · {day(a.created_at)}</span>
                  <span className="tabular-nums">{a.score == null ? "Not scored" : `${a.score}/100`}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Pager label="memos" page={page} more={(data?.length ?? 0) > PAGE} onChange={setPage} />
    </>
  );
}
