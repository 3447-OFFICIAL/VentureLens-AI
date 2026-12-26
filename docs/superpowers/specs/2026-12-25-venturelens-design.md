# VentureLens design

Written during the build, which the owner asked to have completed without review stops. Treat the
choices below as proposals that can still be changed.

## Intent

A diligence workspace for small venture funds in which every AI claim shows its evidence and the
record of each decision stays. See [STRATEGY](../../STRATEGY.md) and [ARCHITECTURE](../../ARCHITECTURE.md).

Not goals: a company database, predicting returns, autonomous investment decisions.

## Approaches

| Approach | Trade-off |
|---|---|
| Patch the original code | Fastest, but tenant isolation, fabricated data and mock controls ran through it |
| **Rebuild in the same stack (chosen)** | Keeps the team's languages and tools; drops Redis, Celery and Qdrant |
| Move to a hosted platform (Supabase, serverless) | Less to operate, but harder to self-host, which matters for NDA-bound data |

## Phases

1. Tenancy, roles, audit chain, evidence-gated analysis, fund returns. Done.
2. Interface on real data only. Done.
3. Containers, CI, documentation. Done.
4. Invitations, reset, two-factor, more file types, figure check, CSV, evaluation, HTTPS, backups. Done.
5. Needs the owner: a real API key and accuracy run, a server and domain, design partners.
