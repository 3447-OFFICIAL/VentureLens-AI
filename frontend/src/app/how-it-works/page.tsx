import type { Metadata } from "next";
import { Site, SignUp } from "@/components/site";

export const metadata: Metadata = { title: "How it works · VentureLens AI" };

// A real sequence, so it is numbered.
const STEPS = [
  ["Add the company and its files", "Upload PDFs (scans included), Word, Excel, CSV or text. You can also import companies from a spreadsheet or your CRM, and forward email to the data room."],
  ["Run the analysis", "Claude reads six areas: team, market, traction, financials, competition and legal. A claim stays only if its quote is found word for word in your files."],
  ["Check the sources", "Open any quote to read the text around it. Figures in a claim that are not in its quote are marked for you to check."],
  ["Work the checklist", "Track diligence items by severity, assign them, and ask the data room questions with the passages beside each answer."],
  ["Vote in committee", "Each member votes for themselves. A deal cannot be closed until your quorum approves it."],
  ["Follow the portfolio", "Book investments, distributions and valuations to see MOIC, DPI and gross IRR. Companies can send their numbers through a link, without an account."],
];

export default function HowItWorks() {
  return (
    <Site>
      <h1 className="max-w-2xl text-3xl leading-tight font-semibold sm:text-4xl">From a data room to a committee decision.</h1>
      <ol className="mt-10 max-w-2xl space-y-8">
        {STEPS.map(([title, body], i) => (
          <li key={title} className="flex gap-4">
            <span aria-hidden className="font-serif text-2xl leading-7 text-primary">{i + 1}</span>
            <div>
              <h2 className="font-semibold">{title}</h2>
              <p className="mt-1 text-muted-foreground">{body}</p>
            </div>
          </li>
        ))}
      </ol>
      <p className="mt-10 max-w-2xl text-sm text-muted-foreground">
        The score is a screening aid computed from the evidence found. Evidence that comes only from the company is capped,
        and an analysis can be wrong or incomplete, so read the sources before you decide.
      </p>
      <div className="mt-6"><SignUp /></div>
    </Site>
  );
}
