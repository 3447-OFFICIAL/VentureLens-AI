import type { Metadata } from "next";
import { Site } from "@/components/site";

export const metadata: Metadata = { title: "Security · VentureLens AI" };

const SECTIONS = [
  ["Signing in", ["Passwords are stored only as bcrypt hashes.", "Two-factor codes, which a firm can require for everyone.", "Single sign-on through your identity provider, once your administrator sets it up.", "Four roles decide who can read, edit, administer and own."]],
  ["Keeping firms apart", ["Every query is limited to the signed-in firm in the application.", "On PostgreSQL, row-level security enforces the same limit again in the database."]],
  ["Keeping a record", ["Changes are written to an audit log in which each entry is chained to the one before, so an edit can be detected.", "Analyses are never edited after they are made.", "Reported figures keep the date your firm learned them."]],
  ["Where your documents go", ["Files are stored on the server you run, or in your S3 bucket if you configure one.", "When you run an analysis or ask a question, the relevant passages are sent to Anthropic's API. The default model requires Anthropic to retain them for 30 days.", "If you turn on search by meaning, data room text is also sent to Voyage AI. It is off unless configured."]],
  ["What we have not done", ["VentureLens is not certified to SOC 2 or ISO 27001.", "It has not had an independent penetration test.", "Backups are not encrypted for you: encrypt them and keep them somewhere else."]],
] as const;

export default function Security() {
  return (
    <Site>
      <h1 className="text-3xl font-semibold sm:text-4xl">Security</h1>
      <p className="mt-3 max-w-2xl text-muted-foreground">What protects your deal data today, and what does not yet.</p>
      <div className="mt-8 max-w-2xl">
        {SECTIONS.map(([title, points]) => (
          <section key={title} className="border-t border-border py-5">
            <h2 className="font-semibold">{title}</h2>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-muted-foreground">
              {points.map((point) => <li key={point}>{point}</li>)}
            </ul>
          </section>
        ))}
      </div>
    </Site>
  );
}
