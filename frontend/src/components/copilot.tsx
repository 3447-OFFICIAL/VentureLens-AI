"use client";

import { useState } from "react";
import { Button, Card, ErrorNote, Input } from "@/components/ui";
import { readEvents, request } from "@/lib/api";

type Source = { chunk_id: string; label: string; text: string };

export function Copilot({ companyId }: { companyId?: string }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [sources, setSources] = useState<Source[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  async function ask(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setAnswer("");
    setSources([]);
    setError(undefined);
    try {
      const response = await request("/copilot", "POST", { query: question, company_id: companyId });
      await readEvents(response, (name, data) => {
        if (name === "sources") setSources(data as Source[]);
        if (name === "token") setAnswer((a) => a + (data as string));
        if (name === "error") setError(data as string);
      });
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  // Replace chunk ids in the answer with the number of the source below.
  const readable = sources.reduce((text, s, i) => text.replaceAll(`[${s.chunk_id}]`, `[${i + 1}]`), answer);

  return (
    <Card title="Ask the data room">
      <form onSubmit={ask} className="flex gap-2">
        <Input aria-label="Question" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="What is the revenue retention?" required minLength={2} maxLength={1000} />
        <Button type="submit" disabled={busy}>{busy ? "Asking…" : "Ask"}</Button>
      </form>
      <div className="mt-4 space-y-4" aria-live="polite">
        <ErrorNote message={error} />
        {readable && <p className="text-sm whitespace-pre-wrap">{readable}</p>}
        {sources.length > 0 && (
          <ol className="space-y-2 text-xs text-muted-foreground">
            {sources.map((s, i) => <li key={s.chunk_id}><strong>[{i + 1}] {s.label}</strong>: {s.text}</li>)}
          </ol>
        )}
      </div>
    </Card>
  );
}
