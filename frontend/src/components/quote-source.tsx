"use client";

import { useState } from "react";
import { ErrorNote, Loading } from "@/components/ui";
import { useData } from "@/lib/api";
import type { Claim } from "@/lib/types";

type Source = { document_id: string; filename: string; page: number | null; before: string; quote: string; after: string };

function Passage({ claim }: { claim: Claim }) {
  const { data, error } = useData<Source>(`/chunks/${claim.chunk_id}?quote=${encodeURIComponent(claim.quote)}`);
  if (error) return <ErrorNote message={error === "Chunk not found" ? "This file was removed from the data room, so its text can no longer be shown." : error} />;
  if (!data) return <Loading />;
  return (
    <>
      <p className="font-serif text-sm leading-relaxed whitespace-pre-wrap">
        {data.before}<mark className="marker">{data.quote}</mark>{data.after}
      </p>
      <a href={`/api/v1/documents/${data.document_id}/file`} className="mt-2 inline-block text-xs text-primary underline">
        Download {data.filename}
      </a>
    </>
  );
}

/** Opens the text around a quote, in place. Fetched only when asked for. */
export function QuoteSource({ claim }: { claim: Claim }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="mt-1">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
        className="py-1 text-xs font-medium text-primary underline">
        {open ? "Hide source" : "Show in source"}
      </button>
      {open && <div className="mt-1 rounded-md border border-border bg-background p-3"><Passage claim={claim} /></div>}
    </div>
  );
}
