"use client";

import { useParams, useRouter } from "next/navigation";
import { useSyncExternalStore } from "react";
import { AnalysisTab } from "@/components/analysis-tab";
import { CommitteeTab } from "@/components/committee";
import { Copilot } from "@/components/copilot";
import { DataRoom } from "@/components/data-room";
import { Diligence } from "@/components/diligence";
import { useMe } from "@/components/me";
import { Numbers } from "@/components/numbers";
import { Badge, Button, Card, ErrorNote, Field, Form, Input, Loading, PageHeader, TextArea, useAction } from "@/components/ui";
import { api, useData } from "@/lib/api";
import type { Company } from "@/lib/types";

const TABS = ["Overview", "Data room", "Analysis", "Diligence", "Numbers", "Committee", "Copilot"] as const;
type Tab = (typeof TABS)[number];
const slug = (name: Tab) => name.toLowerCase().replace(" ", "-");
function watchHash(changed: () => void) {
  window.addEventListener("hashchange", changed);
  return () => window.removeEventListener("hashchange", changed);
}
type Detail = { company: Company; thesis_fit: { label: string; value: string; fits: boolean }[] };

export default function CompanyPage() {
  const { id } = useParams<{ id: string }>();
  const { canWrite, isAdmin } = useMe();
  const router = useRouter();
  const archive = useAction();
  // The open tab lives in the address, so reload, back and shared links keep it.
  const hash = useSyncExternalStore(watchHash, () => window.location.hash, () => "");
  const tab = TABS.find((name) => `#${slug(name)}` === hash) ?? "Overview";
  const open = (name: Tab) => { window.location.assign(`#${slug(name)}`); };

  function onArrow(event: React.KeyboardEvent<HTMLDivElement>) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const next = (TABS.indexOf(tab) + step + TABS.length) % TABS.length;
    open(TABS[next]);
    (event.currentTarget.children[next] as HTMLElement).focus();
  }
  const { data, error, reload } = useData<Detail>(`/companies/${id}`);
  if (!data) return <Loading error={error} />;
  const { company, thesis_fit } = data;

  return (
    <>
      <PageHeader title={company.name} subtitle={[company.sector, company.stage].filter(Boolean).join(" · ")} />
      <div role="tablist" aria-label="Company sections" onKeyDown={onArrow} className="flex flex-wrap gap-1 border-b border-border">
        {TABS.map((name) => (
          <button key={name} type="button" role="tab" aria-selected={tab === name} tabIndex={tab === name ? 0 : -1} onClick={() => open(name)}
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
                <Form submit="Save changes" done="Saved." keepValues onSubmit={async (v) => {
                  // Empty fields are left out by the form; send them so clearing one works.
                  await api(`/companies/${id}`, "PATCH", { sector: null, website: null, description: null, ...v });
                  reload();
                }}>
                  <Field label="Company name"><Input name="name" defaultValue={company.name} required maxLength={160} /></Field>
                  <Field label="Website"><Input name="website" type="url" defaultValue={company.website ?? ""} maxLength={300} placeholder="https://" /></Field>
                  <Field label="Sector"><Input name="sector" defaultValue={company.sector ?? ""} maxLength={80} /></Field>
                  <Field label="Stage"><Input name="stage" defaultValue={company.stage} required maxLength={40} /></Field>
                  <Field label="Description"><TextArea name="description" defaultValue={company.description ?? ""} maxLength={4000} /></Field>
                </Form>
              </Card>
            )}
            {isAdmin && (
              <Card title="Archive">
                <p className="mb-3 text-sm text-muted-foreground">
                  Hides this company, its deals, documents, tasks and numbers from everyone. To erase uploaded files, remove them in the data room first.
                </p>
                <ErrorNote message={archive.error} />
                <Button variant="danger" disabled={archive.busy} onClick={() => {
                  if (!window.confirm(`Archive ${company.name}? This cannot be undone from the app.`)) return;
                  archive.run(async () => {
                    await api(`/companies/${id}`, "DELETE");
                    router.push("/dashboard/companies");
                  });
                }}>Archive company</Button>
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
