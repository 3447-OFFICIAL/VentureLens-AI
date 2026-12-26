"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { AnalysisView } from "@/components/analysis";
import { Loading, PageHeader } from "@/components/ui";
import { useData } from "@/lib/api";
import type { Analysis } from "@/lib/types";

export default function Memo() {
  const { id } = useParams<{ id: string }>();
  const { data, error } = useData<Analysis>(`/analyses/${id}`);
  if (!data) return <Loading error={error} />;
  return (
    <>
      <PageHeader title={data.company_name} actions={<Link href={`/dashboard/companies/${data.company_id}`} className="text-sm underline">Open company</Link>} />
      <AnalysisView analysis={data} />
    </>
  );
}
