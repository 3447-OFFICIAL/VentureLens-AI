# Architecture

```
Browser -> Next.js (pages + /api/v1 proxy) -> FastAPI -> Postgres (rows, chunks, jobs, audit)
                                                 |-> disk or S3 (uploaded files)
                                                 |-> Claude API
                                                 |-> optional: Voyage, CRM, sign-on provider
```

| Part | Choice | Why |
|---|---|---|
| Frontend | Next.js, React, Tailwind | Already in the repo. The proxy keeps cookies same-origin. |
| Backend | FastAPI, SQLAlchemy async, Alembic | Already in the repo; typed validation. |
| Database | Postgres (SQLite for development) | One store to back up, secure and isolate. |
| Engine | LangGraph + Claude, rules in plain Python | Model reads and drafts; code verifies and scores. |
| Jobs | A table in the database | Survives restarts with no broker to run. |

Redis, Celery and Qdrant were removed: the workload did not need them.

## The engine

1. BM25 picks passages for each of six categories. With Voyage set up, meaning-based ranking is
   merged in (reciprocal rank fusion); if Voyage fails, keyword search carries on.
2. Claude returns a rating and claims, each with a chunk id and a quote (structured output).
3. Code drops any claim whose quote is not in that chunk.
4. A sceptic pass may only lower a rating, by at most 20.
5. Code caps factual categories that rest only on company documents, weights them, and withholds a
   total when less than half the weight has evidence.
6. The analysis stores the model, prompt version, document hashes and passage hashes.

A verified quote shows the text is in the document. It does not show the document is true, or that
the claim follows from the quote. A person still has to read it.

Model and prompts: `backend/app/engine/llm.py`, `graph.py`. The default model is `claude-opus-5-6`
(`LLM_MODEL` overrides it). Refusal fallback is on. The model requires 30-day data retention, so
check this against your NDAs.

## Security model

- **Isolation:** the ORM filters every firm-owned query and fails closed; Postgres row-level security
  repeats the rule. The database role must not be a superuser.
- **Sessions:** HttpOnly SameSite=Strict cookie, custom header on writes, membership re-read per request.
  A password change or reset signs out every other session.
- **Accounts:** one-time links are stored as hashes and carried after `#`. TOTP codes cannot be replayed.
  Admins can act only on members below their own role.
- **Sign-on:** OpenID Connect with PKCE, state and nonce. Invited addresses only, linked to the
  provider account on first use. Off while sign-up is open, which would let a stranger claim an address.
- **Integrations:** CRM tokens are encrypted with a key derived from `SECRET_KEY`. API tokens are stored
  as hashes and capped at member rights. A reporting link accepts numbers and reveals only two names.
- **Uploads:** type and size limits, server-chosen paths. The API refuses any request body more than
  1 MB over the upload limit, whatever proxy is in front.
- **Repeated requests:** the database allows one company per name in a firm, one copy of a file per data
  room and one unfinished analysis per company, so a double click or two people at once cannot create duplicates or pay for two runs.
- **Prompt injection:** documents are delimited and declared untrusted, the model has no tools, and
  quotes are checked in code. A hostile document can still skew a rating or the committee text.
- **Committee:** each funding round is voted on afresh and closed deals are final. A cheque size changed
  after approval is logged but does not reset the vote.
- **Audit:** hash chain per firm. Database triggers stop edits to audit logs, analyses and metrics.
  Someone who controls the database could rewrite the chain, so store the head hash elsewhere.

## Running several copies

State lives in the database (jobs, rate limits, sessions) and in file storage. Jobs are claimed with
row locks and kept alive by a heartbeat, the audit chain is locked per firm, and migrations take a lock.
Request metrics are per copy.

## Before a paying customer

Encrypted off-site backups, error tracking and alerts, a penetration test, a data processing
agreement, then SOC 2.
