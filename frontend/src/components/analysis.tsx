"use client";

import { QuoteSource } from "@/components/quote-source";
import { Badge, Button, Card } from "@/components/ui";
import { day } from "@/lib/format";
import type { Analysis } from "@/lib/types";

export function AnalysisView({ analysis }: { analysis: Analysis }) {
  const { categories, findings, committee, review_error } = analysis.result;

  function download() {
    const url = URL.createObjectURL(new Blob([analysis.memo], { type: "text/markdown" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `${analysis.company_name}-memo.md`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-4">
      <Card title={`Memo from ${day(analysis.created_at)}`} actions={<Button variant="ghost" onClick={download}>Download memo</Button>}>
        <p className="text-3xl font-semibold tabular-nums">
          {analysis.score == null ? "Not scored" : `${analysis.score}/100`}
        </p>
        <p className="mt-1 text-sm text-muted-foreground">
          Evidence covers {Math.round(analysis.coverage * 100)}% of the scorecard. The score orders your review queue; it does not predict returns.
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          {analysis.model ? `Model ${analysis.model}` : "No model was used: passages only"} · prompts {analysis.prompt_version}
        </p>
        {review_error && <p className="mt-2 text-sm text-warn">{review_error}</p>}
      </Card>
      {Object.entries(categories).map(([key, category]) => {
        const finding = findings[key];
        return (
          <Card key={key} title={category.title} actions={category.final == null ? <Badge>Not scored</Badge> : <Badge>{category.final}/100</Badge>}>
            {finding.error && <p className="text-sm text-bad">{finding.error}</p>}
            <ul className="space-y-3">
              {finding.claims.map((claim, i) => (
                <li key={i} className="text-sm">
                  <p>{claim.claim}</p>
                  {!!claim.unsupported_figures?.length && (
                    <p className="text-xs text-warn">Check this: {claim.unsupported_figures.join(", ")} does not appear in the quote.</p>
                  )}
                  <blockquote className="mt-2 font-serif text-base leading-relaxed">
                    <span className="marker">“{claim.quote}”</span>
                    <footer className="mt-1 font-sans text-xs text-muted-foreground">
                      {claim.filename}{claim.page ? `, p. ${claim.page}` : ""} · {claim.source_type.replace("_", " ")}
                    </footer>
                  </blockquote>
                  <QuoteSource claim={claim} />
                </li>
              ))}
            </ul>
            {!!finding.dropped && (
              <p className="mt-2 text-xs text-muted-foreground">Claims removed because their quote was not found: {finding.dropped}</p>
            )}
            {finding.claims.length === 0 && finding.passages.length === 0 && (
              <p className="text-sm text-muted-foreground">Nothing in the data room covers this.</p>
            )}
            {finding.passages.length > 0 && (
              <details className="text-sm">
                <summary className="cursor-pointer text-muted-foreground">No verified claim. Show related passages ({finding.passages.length})</summary>
                {finding.passages.map((p, i) => (
                  <p key={i} className="mt-2 text-muted-foreground"><strong>{p.filename}:</strong> {p.text}</p>
                ))}
              </details>
            )}
            {category.notes.length > 0 && finding.claims.length > 0 && (
              <ul className="mt-3 text-xs text-warn">{category.notes.map((note) => <li key={note}>{note}</li>)}</ul>
            )}
          </Card>
        );
      })}
      {committee && (
        <Card title="Committee view (model opinion, not verified)">
          <p className="text-sm whitespace-pre-wrap">{committee}</p>
        </Card>
      )}
    </div>
  );
}
