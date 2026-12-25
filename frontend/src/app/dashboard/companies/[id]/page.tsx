"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { AnalysisTab } from "@/components/analysis-tab";
import { CommitteeTab } from "@/components/committee";
import { Copilot } from "@/components/copilot";
import { DataRoom } from "@/components/data-room";
import { Diligence } from "@/components/diligence";
import { useMe } from "@/components/me";
import { Numbers } from "@/components/numbers";
import { Badge, Card, Field, Form, Input, Loading, PageHeader, TextArea } from "@/components/ui";
import { api, useData } from "@/lib/api";
import type { Company } from "@/lib/types";

const TABS = ["Overview", "Data room", "Analysis", "Diligence", "Numbers", "Committee", "Copilot"] as const;
type Detail = { company: Company; thesis_fit: { label: string; value: string; fits: boolean }[] };

export default function CompanyPage() {
  const { id } = useParams<{ id: string }>();
  const { canWrite } = useMe();
  const [tab, setTab] = useState<(typeof TABS)[number]>("Overview");
  const { data, error, reload } = useData<Detail>(`/companies/${id}`);
  if (!data) return <Loading error={error} />;
  const { company, thesis_fit } = data;

  return (
    <>
      <PageHeader title={company.name} subtitle={[company.sector, company.stage].filter(Boolean).join(" · ")} />
      <div role="tablist" aria-label="Company sections" className="flex gap-1 overflow-x-auto border-b border-border">
        {TABS.map((name) => (
          <button key={name} type="button" role="tab" aria-selected={tab === name} onClick={() => setTab(name)}
            className={`border-b-2 px-3 py-2 text-sm whitespace-nowrap ${tab === name ? "border-primary font-medium" : "border-transparent text-muted-foreground"}`}>
            {name}
          </button>
        ))}
      </div>
      <div role="tabpanel" aria-label={tab}>
        {tab === "Overview" && (
          <div className="grid gap-6 lg:grid-cols-2">
            <Card title="About">
              <p className="text-sm">{company.description || "No description yet."}</p>
              {company.website && <a className="mt-2 block text-sm text-primary underline" href={company.website} rel="noreferrer noopener" target="_blank">{company.website}</a>}
              <ul className="mt-4 space-y-2 text-sm">
                {thesis_fit.map((check) => (
                  <li key={check.label} className="flex justify-between">
                    <span>{check.label}: {check.value}</span>
                    <Badge tone={check.fits ? "good" : "warn"}>{check.fits ? "Fits thesis" : "Outside thesis"}</Badge>
                  </li>
                ))}
              </ul>
            </Card>
            {canWrite && (
              <Card title="Edit">
                <Form submit="Save changes" onSubmit={async (v) => { await api(`/companies/${id}`, "PATCH", v); reload(); }}>
                  <Field label="Sector"><Input name="sector" defaultValue={company.sector ?? ""} maxLength={80} /></Field>
                  <Field label="Stage"><Input name="stage" defaultValue={company.stage} required maxLength={40} /></Field>
                  <Field label="Description"><TextArea name="description" defaultValue={company.description ?? ""} maxLength={4000} /></Field>
                </Form>
              </Card>
            )}
          </div>
        )}
        {tab === "Data room" && <DataRoom companyId={id} />}
        {tab === "Analysis" && <AnalysisTab companyId={id} />}
        {tab === "Diligence" && <Diligence companyId={id} />}
        {tab === "Numbers" && <Numbers companyId={id} />}
        {tab === "Committee" && <CommitteeTab companyId={id} />}
        {tab === "Copilot" && <Copilot companyId={id} />}
      </div>
    </>
  );
}
