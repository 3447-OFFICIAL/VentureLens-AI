import Link from "next/link";

const POINTS = [
  ["Claims quote their source", "A finding appears only when its quote is found word for word in your data room. Everything else is left out."],
  ["Code scores, people decide", "Company-only evidence is capped, a sceptic pass can only lower a score, and a deal cannot close without your committee."],
  ["A record you can check", "Analyses are never edited, metrics keep what you knew and when, and the audit trail is hash-chained."],
  ["Your firm only", "Each firm is separated in the application and again in the database."],
];

export default function Home() {
  return (
    <main className="mx-auto w-full max-w-5xl px-6 py-16">
      <p className="font-semibold">VentureLens AI</p>
      <div className="mt-10 grid items-start gap-10 lg:grid-cols-[1.1fr_1fr]">
        <div>
          <h1 className="text-4xl leading-tight font-semibold sm:text-5xl">Diligence where every claim shows its evidence.</h1>
          <p className="mt-5 max-w-xl text-muted-foreground">
            A workspace for small venture funds: pipeline, data room, memo, committee vote and portfolio returns in one place.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href="/signup" className="rounded-md bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground hover:opacity-90">Create your firm</Link>
            <Link href="/login" className="rounded-md border border-input px-4 py-2.5 text-sm font-medium hover:bg-accent">Sign in</Link>
          </div>
        </div>
        <figure className="rounded-lg border border-border bg-card p-6">
          <figcaption className="text-sm text-muted-foreground">How a finding reads (fictional company)</figcaption>
          <p className="mt-4 font-medium">Existing customers are spending more each year.</p>
          <blockquote className="mt-3 font-serif text-lg leading-relaxed">
            Annual recurring revenue reached 840,000 dollars with 11 paying customers.{" "}
            <span className="marker">Net revenue retention over the last twelve months was 117 percent.</span>{" "}
            The largest customer is 34 percent of revenue.
          </blockquote>
          <p className="mt-3 text-sm text-muted-foreground">Data room, page 2. Stated by the company, not yet checked independently.</p>
        </figure>
      </div>
      <dl className="mt-16 grid gap-x-10 sm:grid-cols-2">
        {POINTS.map(([title, body]) => (
          <div key={title} className="border-t border-border py-5">
            <dt className="font-semibold">{title}</dt>
            <dd className="mt-1 text-sm text-muted-foreground">{body}</dd>
          </div>
        ))}
      </dl>
    </main>
  );
}
