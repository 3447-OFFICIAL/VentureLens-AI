import type { Metadata } from "next";
import { LegalDocument, operator, type Section } from "@/components/legal";

export const metadata: Metadata = { title: "Privacy notice" };
export const dynamic = "force-dynamic"; // the operator's details are read when running

export default function Privacy() {
  const who = operator();
  const sections: Section[] = [
    ["Who is responsible", [
      `${who.name}, ${who.address}, runs this service. Write to ${who.email} about anything on this page.`,
      "For your account, the sign-in records and the security records, we decide how the data is used (we are the controller).",
      "For what a firm puts into its workspace, such as company files, notes, votes and figures, the firm decides and we act on its instructions (we are its processor). If your details are in a firm's workspace, ask that firm first.",
    ]],
    ["What we hold", [[
      "Account: your name, work email, role and firm. A scrambled (bcrypt) form of your password, never the password itself. If you turn on two-factor sign-in, its secret key and scrambled recovery codes. With single sign-on, your identifier at the provider.",
      "Workspace content: companies, deals, files and the text read from them, analyses, checklists, committee votes and notes, tasks, figures and cash flows. Files and emails added to a data room can contain details about founders, staff and others.",
      "History: who changed what and when, including the old and new values, names and email addresses among them.",
      "Security: your IP address and email address, counted for a short time to stop repeated sign-in attempts. Server logs record the request, its result and how long it took, without your IP address or email. Error reports in those logs can contain fragments of what was being processed.",
      "Connections: if a firm links HubSpot or Affinity, the access token, kept encrypted, and the companies imported.",
    ]]],
    ["Where it comes from", [
      "From you; from the firm that invited you; from a portfolio company that sends figures through a reporting link; from emails a firm forwards to its data room; and from a CRM or sign-on provider a firm connects.",
    ]],
    ["Why we use it", [[
      "To provide the service you or your firm asked for (performing a contract).",
      "To keep accounts safe, prevent abuse and keep a record of changes (our legitimate interest and the firm's).",
      "To meet legal duties.",
    ], "We do not sell personal data, show advertising or use it to build profiles of you. Scores sort a firm's review queue; people make the decisions."]],
    ["Who else receives it", [[
      `${who.hosting}: hosts the service and stores its data.`,
      "Anthropic, when AI analysis is turned on: the company's name and stage, the relevant passages from its files, and questions you ask. Anthropic deletes this within a limited period, normally 30 days, and keeps it longer only if it is flagged as breaking its usage rules or the law requires it. Under its commercial terms it does not train its models on this data.",
      "Voyage AI, only when search by meaning is turned on: the text of data room files and your search words.",
      "Our email provider, when email is set up: your address and invitation or password links.",
      "Your sign-on provider, and HubSpot or Affinity, only if a firm connects them.",
      "Authorities, when the law requires it.",
    ], "Some of these companies are outside your country, including in the United States. Where the law requires safeguards for such transfers, such as standard contractual clauses, we use them."]],
    ["How long we keep it", [[
      "Accounts and workspace content: until you or your firm delete them.",
      "A removed file: its text and the file are erased at once. Quotes already copied into analyses stay, because analyses are never edited.",
      "Removed or archived companies and records: hidden, but kept until the firm is deleted.",
      "History: kept until the firm is deleted, including after a member deletes their account.",
      "Sign-in sessions end after 8 hours. Invitation links work for 7 days, password links for 1 hour, reporting links for 30 days.",
      "Sign-in attempt counts: cleared shortly afterwards, usually within about an hour.",
      `Backups: up to ${who.backupDays} days after the data is deleted from the service.`,
    ]]],
    ["Cookies", [
      "We set one cookie to keep you signed in, and a second for a few minutes during single sign-on. Both are needed for the service to work. There are no advertising or analytics cookies.",
    ]],
    ["Your choices and rights", [
      "Depending on where you live, you can ask to see, correct, delete, restrict or receive a copy of your data, object to our use of it, and complain to your data protection authority.",
      "You can delete your account, and an owner can delete the whole firm, under Account. Companies and analytics can be downloaded as CSV files, and each data room file can be downloaded.",
      `For anything else, write to ${who.email}.`,
    ]],
    ["Security", [
      "Firms' data is kept apart, passwords are scrambled and changes are recorded. No system is perfectly safe. The Security page says what protects the data and what has not been done.",
    ]],
    ["Changes and age", [
      "We will update this page when our handling of data changes, and tell account holders about important changes. The service is for professionals and not for anyone under 18.",
    ]],
  ];
  return <LegalDocument title="Privacy notice" updated="28 December 2026" sections={sections}
    intro="What this service knows about people, why, who else sees it and how to get it removed." />;
}
