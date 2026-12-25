# Architecture

```
Browser -> Next.js (pages + /api/v1 proxy) -> FastAPI -> Postgres (rows, chunks, jobs, audit)
                                                 |-> disk (uploaded files)
                                                 |-> Claude API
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

1. BM25 picks passages for each of six categories.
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
- **Uploads:** type and size limits, server-chosen paths. Put a request size limit on your proxy too.
- **Prompt injection:** documents are delimited and declared untrusted, the model has no tools, and
  quotes are checked in code. A hostile document can still skew a rating or the committee text.
- **Committee:** each funding round is voted on afresh and closed deals are final. A cheque size changed
  after approval is logged but does not reset the vote.
- **Audit:** hash chain per firm. Database triggers stop edits to audit logs, analyses and metrics.
  Someone who controls the database could rewrite the chain, so store the head hash elsewhere.

## Before a paying customer

Object storage, shared rate limits, SSO, enforced MFA, encrypted off-site backups, error tracking and alerts, a penetration test, a data processing agreement, then SOC 2.
