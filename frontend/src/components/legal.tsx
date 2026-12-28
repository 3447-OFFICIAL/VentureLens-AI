import Link from "next/link";
import { Site } from "@/components/site";

/** Who runs this copy. The documents stay marked as drafts until every one of these is set. */
export function operator() {
  const env = process.env;
  const facts = {
    name: env.LEGAL_NAME, email: env.LEGAL_EMAIL, address: env.LEGAL_ADDRESS,
    country: env.LEGAL_COUNTRY, hosting: env.LEGAL_HOSTING, backupDays: env.LEGAL_BACKUP_DAYS,
  };
  return {
    draft: Object.values(facts).some((value) => !value),
    name: facts.name || "[name of the operator]",
    email: facts.email || "[contact email]",
    address: facts.address || "[postal address]",
    country: facts.country || "[country]",
    hosting: facts.hosting || "[hosting provider and region]",
    backupDays: facts.backupDays || "[number]",
  };
}

export type Section = [title: string, paragraphs: (string | string[])[]];

export function LegalDocument({ title, updated, intro, sections }: { title: string; updated: string; intro: string; sections: Section[] }) {
  return (
    <Site>
      <h1 className="text-3xl font-semibold sm:text-4xl">{title}</h1>
      <p className="mt-2 text-sm text-muted-foreground">Last updated {updated}</p>
      {operator().draft && (
        <p className="mt-4 max-w-2xl rounded-md border border-warn/50 px-3 py-2 text-sm text-warn">
          Draft: not ready to rely on. The operator of this copy has not filled in who they are, and a lawyer should check this text.
        </p>
      )}
      <p className="mt-4 max-w-2xl">{intro}</p>
      <div className="mt-8 max-w-2xl">
        {sections.map(([heading, parts]) => (
          <section key={heading} className="border-t border-border py-5">
            <h2 className="font-semibold">{heading}</h2>
            {parts.map((part) => typeof part === "string"
              ? <p key={part} className="mt-2 text-sm text-muted-foreground">{part}</p>
              : (
                <ul key={part[0]} className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted-foreground">
                  {part.map((point) => <li key={point}>{point}</li>)}
                </ul>
              ))}
          </section>
        ))}
        <p className="text-sm"><Link href="/privacy" className="underline">Privacy notice</Link> · <Link href="/terms" className="underline">Terms of use</Link></p>
      </div>
    </Site>
  );
}
