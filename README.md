# VentureLens AI

Evidence-gated diligence workspace for small venture funds: pipeline, data room, cited memos,
committee votes, portfolio returns and an audit trail.

## What it does

- **Data room and analysis.** Upload documents. Claude assesses six categories, and a claim is kept
  only if its quote is found word for word in the cited passage. Scores are computed in code.
- **Ask the data room.** Answers with the source passages beside them.
- **Committee.** One vote per signed-in member. A deal cannot close until the quorum approves.
- **Portfolio.** MOIC, DPI and gross IRR from booked cash flows; runway alerts from metrics.
- **Records.** Point-in-time metrics, analyses that are never edited, a hash-chained audit log.

## Run it

```bash
cp .env.example .env   # fill in the three secrets; add ANTHROPIC_API_KEY when you have one
docker compose up --build
```

Open http://localhost:3000 and create your firm. Without an API key everything works except the
AI analysis and written answers. Secure cookies need HTTPS or `localhost`.

## Develop

```bash
cd backend && pip install -r requirements-dev.txt && SEED_DEMO=true uvicorn main:app --reload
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

- One API process: uploads are on local disk and rate limits are in memory.
- No email: no invitations or password reset. Admins hand out a temporary password, shown once.
  A removed member's email cannot be added again.
- No single sign-on or multi-factor authentication. No OCR for scanned PDFs.
- Keyword search (BM25), not semantic search.
- Claude calls have been tested against a stand-in server, not yet with a real API key.
- `k8s/` and `infra/` are untested templates. They would create billable AWS resources.
- Not certified (no SOC 2 or ISO 27001) and not penetration tested.
