# VentureLens AI

Evidence-gated diligence workspace for small venture funds: pipeline, data room, cited memos,
committee votes, portfolio returns and an audit trail.

## What it does

- **Data room and analysis.** Upload PDF (scans included), Word, Excel, CSV or text. Claude assesses six categories, and a claim is kept
  only if its quote is found word for word in the cited passage. Scores are computed in code.
- **Ask the data room.** Answers with the source passages beside them.
- **Committee.** One vote per signed-in member. A deal cannot close until the quorum approves.
- **Portfolio.** MOIC, DPI and gross IRR from booked cash flows; runway alerts from metrics.
- **Accounts.** Invite links, password reset, two-factor sign-in (a firm can require it), single sign-on, four roles.
- **Bringing data in.** CSV, HubSpot and Affinity import, email intake, and reporting links that portfolio
  companies fill in without an account.
- **Across the firm.** Search every data room, one queue each for diligence and committee, alerts, and
  analytics with a CSV export.
- **Records.** Point-in-time metrics, analyses that are never edited, a hash-chained audit log.

## Run it

```bash
cp .env.example .env   # fill in the three secrets; add ANTHROPIC_API_KEY when you have one
docker compose up --build
```

Open http://localhost:3000 and create your firm. Without an API key everything works except the
AI analysis and written answers. Secure cookies need HTTPS or `localhost`.

### With HTTPS on a server

Point your domain at the server, set `DOMAIN` in `.env`, then:

```bash
docker compose -f docker-compose.yml -f docker-compose.tls.yml up -d --build
```

This setup limits sign-in attempts by each visitor's address. If you put a different proxy in
front, have it replace `X-Forwarded-For` with the real address and set `TRUST_PROXY=true`.
Without that, all visitors share one limit.

### Back up and restore

```bash
scripts/backup.sh
```

```bash
scripts/restore.sh backups/<folder> --yes
```

Restoring replaces all current data. Backups are not encrypted: encrypt them and store them
elsewhere.

If you ran the earlier version of this project, its data is not carried over: it used a different
database layout. Its `pgdata` volume is left untouched, so you can still read it with Postgres 15.

### Check AI accuracy

With `ANTHROPIC_API_KEY` set, this calls Claude (billed) on a synthetic data room and writes
`backend/eval/report.md` for you to mark:

```bash
cd backend && python -m eval.run
```

### Upgrading

Migrations run when the API starts. Migration 0004 stops if a firm already has two companies with the
same name: rename or delete one, then start again.
Migration 0005 does the same for a data room that holds two copies of one file: remove one.
Migration 0006 lets an owner's deletion remove that one firm's history.
The SQLite development database is not migrated, so delete it after pulling model changes.

Every quote in a memo has **Show in source**, which opens the text around it with the quote
highlighted.

## Deleting a firm or an account

Both are under **Account**, ask for the password (and, for a firm, its name) and cannot be undone.
An owner deletes the whole firm: companies, documents, files, analyses, history and accounts.
Anyone else deletes their own account; their work stays under "Erased user", and history entries
already written keep the names they recorded. Old backups still hold the data until you remove them.

An invitation that is never accepted stops reserving its email address once the link expires
(unless single sign-on is on).

## Optional features

Each is off until its settings are in `.env` (see `.env.example`).

| Feature | Settings | Note |
|---|---|---|
| Single sign-on | `OIDC_*`, `APP_URL`, `ALLOW_SIGNUP=false` | Create your firm first, then turn sign-up off. |
| Search by meaning | `VOYAGE_API_KEY` | Sends data room text to Voyage AI. Run `python -m app.backfill` for files already uploaded. |
| Files in S3 | `S3_BUCKET` and AWS credentials | Needed to run API copies on more than one server. |

**Several API copies** on one server share the database and the file volume:

```bash
docker compose up -d --build --scale api=3
```

**Email intake.** Create an API token under Settings, then have your mail rule or automation send each
raw message. It is filed under the company named in the subject, like `[Ledgerline]`, or matched by
the company's web domain. Attachments go in with it.

```bash
curl -X POST https://app.example.com/api/v1/inbound/email -H "Authorization: Bearer $TOKEN" -H "Content-Type: message/rfc822" --data-binary @message.eml
```

A token has member rights, so it can also start a CRM import on a schedule
(`POST /api/v1/integrations/hubspot/sync`).

## Develop

```bash
cd backend && pip install -r requirements-dev.txt && SEED_DEMO=true uvicorn main:app --reload   # tesseract-ocr for scanned PDFs
```

```bash
cd frontend && npm ci && npm run dev
```

Demo sign-in (development only): `demo@venturelens.example.com` / `demo-password-123`.
API docs: http://localhost:8000/api/docs.

## Test

```bash
cd backend && pytest && ruff check .
```

```bash
cd frontend && npm run lint && npm run typecheck && npm run build && npm run e2e
```

Set `TEST_DATABASE_URL` to a Postgres database owned by a non-superuser to include the
row-level security test. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and
[docs/STRATEGY.md](docs/STRATEGY.md).

## Known limits

- CRM import is one way and on demand: new companies only. Nothing is written back.
- Email has to be sent to the API by a rule or automation; there is no mailbox connection.
- Two-factor secrets are stored in the database without separate encryption.
- API tokens skip two-factor sign-in and stay valid until revoked or their creator leaves the firm.
- Search by meaning compares every passage of a firm in memory: fine for thousands, not millions.
- OCR reads English, up to 100 scanned pages a file.
- Claude, Voyage, HubSpot, Affinity and sign-on providers have been tested against stand-ins only.
- `k8s/` and `infra/` are untested templates. They would create billable AWS resources.
- Not certified (no SOC 2 or ISO 27001) and not penetration tested.

## Privacy notice and terms

`/privacy` and `/terms` describe what this software does. Set the six `LEGAL_*` values in `.env` with
who you are; until then both pages say they are drafts. Have a lawyer check them before real use,
above all the liability limit and the governing law, and change them if you change what data goes where.

## Licence

All rights reserved. No licence is granted to use, copy, change or distribute this code.
