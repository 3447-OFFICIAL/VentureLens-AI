import type { Metadata } from "next";
import { LegalDocument, operator, type Section } from "@/components/legal";

export const metadata: Metadata = { title: "Terms of use" };
export const dynamic = "force-dynamic";

export default function Terms() {
  const who = operator();
  const sections: Section[] = [
    ["The agreement", [
      `These terms are between you and ${who.name}, ${who.address}. By creating or using an account you accept them. If you act for a firm, you confirm you may accept them for it.`,
      "A signed written agreement between us and your firm comes first where the two differ.",
    ]],
    ["Accounts", [[
      "You must be at least 18 and give accurate details.",
      "Keep your password and links to yourself, and tell us promptly if someone else may have used your account.",
      "A firm's owner and admins decide who has access and what each person may do.",
    ]]],
    ["Your content", [
      "Your firm keeps all rights in what it puts in. You let us store, copy and process it only as needed to provide the service, including sending it to the providers named in the privacy notice.",
      "You confirm you have the right to upload it and share it with us, including any personal or confidential information inside it.",
      "We keep your content confidential and do not use it to train models.",
    ]],
    ["Not investment advice", [
      "The service helps a committee organise evidence. It does not give investment, legal, tax or accounting advice, and no score predicts returns.",
      "AI output and automatic figures can be wrong or incomplete, even with a quote beside them. Check the source before relying on anything. Your firm makes its own decisions and answers for them.",
    ]],
    ["Acceptable use", [["Do not break the law or infringe anyone's rights.", "Do not try to reach another firm's data, get round security limits, overload the service or upload harmful code.", "Do not resell the service or copy its software."]]],
    ["Our software", [`The software and its design belong to their owner. All rights are reserved. You may use this service under these terms and receive no licence to the code.`]],
    ["Availability and changes", [
      "We may change the service, and we try to keep it available but do not promise it will be uninterrupted or free of errors. Keep your own copies of anything you cannot afford to lose.",
    ]],
    ["Ending", [
      "You can stop at any time by deleting your account or, as owner, the firm. Deletion cannot be undone. We may suspend or end access for a serious breach of these terms, or if we close the service, with notice where we reasonably can and time to take your data out.",
    ]],
    ["Liability", [
      "The service is provided as it is, without warranties beyond those the law does not let us exclude.",
      "We are not liable for investment losses, lost profits or indirect losses. Our total liability for any claim is limited to what your firm paid us for the service in the 12 months before it.",
      "Nothing here limits liability that cannot be limited by law, including for fraud, or for death or personal injury caused by negligence, or your rights as a consumer.",
    ]],
    ["Law and contact", [
      `The law of ${who.country} applies, and its courts decide disputes, unless the law where you live gives you a right that cannot be removed.`,
      `If we change these terms in a way that matters, we will tell account holders before the change applies. Questions: ${who.email}.`,
    ]],
  ];
  return <LegalDocument title="Terms of use" updated="28 December 2026" sections={sections}
    intro="The rules for using this service, in plain words." />;
}
