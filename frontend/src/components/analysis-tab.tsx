"use client";

import { useEffect, useState } from "react";
import { AnalysisView } from "@/components/analysis";
import { useMe } from "@/components/me";
import { Button, Card, Empty, ErrorNote, Loading, useAction } from "@/components/ui";
import { api, useData } from "@/lib/api";
import type { Analysis, AnalysisSummary, Job } from "@/lib/types";

function Latest({ id }: { id: string }) {
  const { data, error } = useData<Analysis>(`/analyses/${id}`);
  return data ? <AnalysisView analysis={data} /> : <Loading error={error} />;
}

export function AnalysisTab({ companyId }: { companyId: string }) {
  const { canWrite } = useMe();
  const { data, error, reload } = useData<AnalysisSummary[]>(`/analyses?company_id=${companyId}`);
  const [job, setJob] = useState<Job>();
  const start = useAction();
  const pending = job?.status === "queued" || job?.status === "running";

  useEffect(() => {
    if (!job || !pending) return;
    const timer = setTimeout(async () => {
      const next = await api<Job>(`/jobs/${job.id}`).catch(() => ({ ...job }));
      setJob(next);
      if (next.status === "done") reload();
    }, 1500);
    return () => clearTimeout(timer);
  }, [job, pending, reload]);

  return (
    <div className="space-y-4">
      {canWrite && (
        <Card>
          <div className="flex flex-wrap items-center gap-3">
            <Button disabled={start.busy || pending} onClick={() => start.run(async () => setJob(await api<Job>(`/companies/${companyId}/analyses`, "POST")))}>
              {pending ? "Analysing…" : "Run analysis"}
            </Button>
            <p role="status" className="text-sm text-muted-foreground">
              {pending ? "Reading the data room. This can take a few minutes." : "Claims are kept only if their quote is found in your documents."}
            </p>
          </div>
          <ErrorNote message={start.error ?? (job?.status === "failed" ? job.error ?? "The analysis failed." : undefined)} />
        </Card>
      )}
      {!data ? <Loading error={error} /> : data.length === 0 ? <Empty>No analysis yet.</Empty> : <Latest key={data[0].id} id={data[0].id} />}
    </div>
  );
}
