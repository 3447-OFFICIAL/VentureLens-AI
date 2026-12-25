# Strategy

Researched December 2026. Competitor and adoption figures come from secondary write-ups that have not
been checked against primary sources. Prices and targets below are proposals to test, not findings.

## The idea

Small funds read many data rooms with few people. General AI tools can summarise, but a partner cannot
tell which sentence came from where, and pasting deal material into them may breach an NDA.

**VentureLens: diligence where every claim shows its evidence, and the record of the decision stays.**

First customer: funds with 2 to 10 investors, pre-seed to Series A, using spreadsheets and documents.

## Market

| Product | Strength | Gap we aim at |
|---|---|---|
| Harmonic | Company sourcing data | Not diligence or decision records |
| Affinity | Relationship CRM for private capital (about $2,000 to $2,700 a seat a year) | Light on data room evidence |
| Hebbia | Document analysis at scale | Enterprise sales, quoted pricing |
| PitchBook, AlphaSense | Market data and research | Not the fund's own workflow |
| Attio, Visible | CRM, portfolio reporting | Not diligence |

We do not compete on company data. We do not have it, and building it is another business.

A 2026 Affinity survey (as reported) has most firms using AI for daily work and research, and far fewer
using it inside the investment decision. That gap is the opening, and trust is the reason for it.

## What research says, and what we did with it

- **DealsFlow (arXiv:2610.32380):** code-weighted scoring with cited evidence and a sceptic pass ranked
  deals a little better (Spearman 0.45 against 0.38) and cut analyst time from about 45 to 19 minutes;
  most reports still needed a correction. We adopted the guardrails and make no prediction claim.
- **VCBench (arXiv:2509.14448):** success is very rare (market index precision 1.9%), so any
  "AI picks winners" claim needs strong proof. We make none.
- **Prompt injection (arXiv:2606.09005, 2606.18530):** prompting alone does not stop it, so checks are
  in code and the model has no tools.

## Theories to test

| Theory | Test | Drop it if |
|---|---|---|
| Quoted evidence cuts first-read time | 5 funds, 10 deals each, timed with and without | Saving is under 30% |
| Partners trust cited memos enough to use in committee | Count memos opened at committee | Under half after a month |
| Data isolation and self-hosting win deals | Ask in 20 sales calls | Fewer than 5 raise it |
| Funds will pay per firm, not per seat | Offer both | Seats clearly preferred |

## Business

**Price (to test):** free for one user and three companies; $400 a month per fund up to 8 users;
self-hosted from $15,000 a year. Watch model cost per analysis (`provenance.usage` records tokens)
and keep it under 20% of price.

**Go to market:** interview 20 emerging managers; run 3 to 5 unpaid design partners on their real
deals; publish how claims are verified, with failures; sell through fund-of-funds, accelerators and
platform teams. One partner referring another is the channel that matters.

## Launch

| When | Do | Gate |
|---|---|---|
| Weeks 1 to 2 | Add the API key, build an evaluation set of 30 hand-checked documents | 90% of claims judged supported |
| Weeks 3 to 6 | Host with TLS and backups; 3 design partners | Weekly use by 2 of them |
| Weeks 7 to 12 | SSO, enforced 2FA, penetration test | First paid pilot |
| Months 4 to 6 | CRM and email import, SOC 2 preparation | 10 paying funds |

## Survival

- **Model vendors add the same feature.** Value must sit in the workflow and record: thesis,
  committee, history, returns.
- **One wrong number destroys trust.** Measure claim accuracy on every prompt or model change.
- **Small market.** Venture funds are few. Family offices, corporate venture and private equity
  search funds use the same flow.
- **Incumbents bundle it.** Integrate with their CRM instead of replacing it.
- **Confidentiality incident.** It would end the company. Isolation and a penetration test come first.

## Next build, in order

Done since the first release: evaluation harness, invitations, password reset, two-factor sign-in,
OCR, Word and Excel files, a figure check, CSV import and export.


1. Run the evaluation with a real key, grow it to 30 hand-checked documents and track the results.
2. Single sign-on, and a firm setting that requires two-factor sign-in.
3. Object storage and shared rate limits, so the API can run as several copies.
4. Semantic search, if the evaluation shows keyword search missing evidence.
5. CRM and email sync, and portfolio company reporting links.
