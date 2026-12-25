"use client";

import { useEffect, useRef } from "react";
import { useMe } from "@/components/me";
import { Badge, Button, Card, Empty, ErrorNote, Field, Input, Loading, Select, useAction } from "@/components/ui";
import { api, useData } from "@/lib/api";
import { day } from "@/lib/format";
import type { Doc } from "@/lib/types";

export function DataRoom({ companyId }: { companyId: string }) {
  const { canWrite } = useMe();
  const { data, error, reload } = useData<Doc[]>(`/companies/${companyId}/documents`);
  const upload = useAction();
  const source = useRef<HTMLSelectElement>(null);
  const indexing = data?.some((d) => d.status === "processing");

  useEffect(() => {
    if (!indexing) return;
    const timer = setInterval(reload, 1500);
    return () => clearInterval(timer);
  }, [indexing, reload]);

  async function send(input: HTMLInputElement) {
    await upload.run(async () => {
      for (const file of input.files ?? []) {
        const body = new FormData();
        body.append("file", file);
        body.append("source_type", source.current!.value);
        await api(`/companies/${companyId}/documents`, "POST", body);
      }
    });
    input.value = "";
    reload();
  }

  return (
    <Card title="Data room">
      {canWrite && (
        <div className="mb-4 grid gap-3 sm:grid-cols-2">
          <Field label="Who wrote it">
            <Select ref={source} defaultValue="company">
              <option value="company">The company itself</option>
              <option value="third_party">Independent third party</option>
              <option value="registry">Official registry</option>
            </Select>
          </Field>
          <Field label="Upload PDF, Word, Excel, CSV or text">
            <Input type="file" multiple accept=".pdf,.txt,.md,.csv,.docx,.xlsx" disabled={upload.busy} onChange={(e) => send(e.target)} />
          </Field>
        </div>
      )}
      <ErrorNote message={upload.error} />
      {!data ? <Loading error={error} /> : data.length === 0 ? <Empty>No documents yet.</Empty> : (
        <ul className="divide-y divide-border">
          {data.map((doc) => (
            <li key={doc.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
              <div className="min-w-0">
                <a href={`/api/v1/documents/${doc.id}/file`} className="font-medium hover:underline">{doc.filename}</a>
                <p className="text-xs text-muted-foreground">
                  {doc.source_type.replace("_", " ")} · {Math.max(1, Math.round(doc.size / 1024))} KB · {day(doc.created_at)}
                </p>
                {doc.error && <p className="text-xs text-red-300">{doc.error}</p>}
              </div>
              <div className="flex items-center gap-2" aria-live="polite">
                <Badge tone={doc.status === "indexed" ? "good" : doc.status === "failed" ? "bad" : "warn"}>{doc.status}</Badge>
                {canWrite && (
                  <Button variant="danger" onClick={async () => {
                    if (!window.confirm(`Remove ${doc.filename} from the data room?`)) return;
                    await upload.run(() => api(`/documents/${doc.id}`, "DELETE"));
                    reload();
                  }}>Remove</Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
