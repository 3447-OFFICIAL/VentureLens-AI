import Link from "next/link";

const POINTS = [
  ["Claims quote their source", "A finding appears only when its quote is found word for word in your data room. Everything else is left out."],
  ["Code scores, people decide", "Company-only evidence is capped, a sceptic pass can only lower a score, and a deal cannot close without your committee."],
  ["A record you can check", "Analyses are never edited, metrics keep what you knew and when, and the audit trail is hash-chained."],
  ["Your firm only", "Each firm is separated in the application and again in the database."],
];

export default function Home() {
  return (
    <main className="mx-auto max-w-4xl px-6 py-20">
      <p className="text-sm font-medium text-primary">VentureLens AI</p>
      <h1 className="mt-3 text-4xl font-semibold tracking-tight sm:text-5xl">Diligence where every claim shows its evidence.</h1>
      <p className="mt-4 max-w-2xl text-muted-foreground">
        A workspace for small venture funds: pipeline, data room, memo, committee vote and portfolio returns in one place.
      </p>
      <div className="mt-8 flex gap-3">
        <Link href="/signup" className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground">Create your firm</Link>
        <Link href="/login" className="rounded-md border border-border px-4 py-2 text-sm font-medium">Sign in</Link>
      </div>
      <ul className="mt-16 grid gap-4 sm:grid-cols-2">
        {POINTS.map(([title, body]) => (
          <li key={title} className="rounded-xl border border-border bg-card p-5">
            <h2 className="font-semibold">{title}</h2>
            <p className="mt-2 text-sm text-muted-foreground">{body}</p>
          </li>
        ))}
      </ul>
    </main>
  );
}
