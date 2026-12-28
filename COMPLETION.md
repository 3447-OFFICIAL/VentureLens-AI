# Completion record

Audit of commit b641ecc, then fixes committed directly to `main`. CI was skipped on purpose (`[skip ci]`):
GitHub Actions minutes are used up, so every check below was run by hand.

**Verdict: not complete.** The faults found in the code are fixed except those listed as not fixed or
not changed. Real Claude, Voyage, email, SSO, CRM and S3 have never been called, so those paths are unproven.

## Problems

| ID | Priority | Problem | State | Notes |
|---|---|---|---|---|
| P01 | P0 | A mistyped year made the portfolio return 500 for good | Fixed | Dates before 1970 refused; old bad rows no longer crash the sums; admins can remove a cash flow |
| P02 | P0 | Huge amounts broke the dashboard | Fixed | Amounts capped at 1e12 |
| P03 | P1 | A refused upload or a crash broke the next request | Fixed | Oversized bodies are read and discarded; a 500 announces the connection closes |
| P04 | P1 | NUL byte gave 500 | Fixed | Now 422 |
| P05 | P1 | Rate limits see the web server's address | Documented | The HTTPS compose file already set TRUST_PROXY; other proxies need it (README). The local-only setup still shares one limit |
| P06 | P1 | Removed documents stayed in the database and on disk | Fixed | Text and file are erased. Quotes already copied into saved analyses stay (analyses are never edited) |
| P07 | P1 | No way to delete records | Partly fixed | Archive company; remove deal, checklist item, cash flow. Erasing a whole account or firm is NOT built |
| P08 | P1 | Checklist added twice at once duplicated | Fixed | Lock per company (PostgreSQL) |
| P09 | P2 | Duplicate deals accepted | Not changed | Existing tests create several deals per company on purpose; needs your rule |
| P10 | P2 | Session cookie worked after sign-out | Fixed | Sign-out now ends every session of that person |
| P11 | P2 | API tokens survived a password change | Fixed | Revoked on change and reset |
| P12 | P2 | An email added by one firm is blocked for others | Not fixed | Needs email verification or multi-firm membership |
| P13 | P2 | CSV import refused common formats | Fixed | Windows, UTF-16, semicolon, tab; export/import round trip |
| P14 | P2 | Gross margin over 100 accepted | Fixed | Refused |
| P15 | P2 | No length limit on thesis entries | Fixed | 80 and 40 characters |
| P16 | P1 | A failing AI key saved an empty memo as done | Fixed | The job retries, then fails with a message |
| P17 | P1 | A crash left a job running for 20 minutes | Fixed | Picked up after 2 minutes |
| P18 | P2 | One slow job blocked all firms | Fixed | 3 workers per process on PostgreSQL |
| P19 | P1 | A deal amount could not be edited | Fixed | Edit on the pipeline |
| P20 | P2 | Firm-wide search slow and stalls the server | Improved | 8,000 passages: 0.37s to 0.28s, longest stall 134ms to 69ms. Still grows with data |
| P21 | P2 | Dashboard and portfolio slow | Improved | About 0.45s to 0.24s on 14,400 figures |
| P22 | P2 | Holdings table unreadable on a phone | Fixed | Scrolls sideways without wrapping |
| P23 | P2 | Raw error on a broken reporting link | Fixed | Plain message |
| P24 | P2 | Viewer saw an enabled Save thesis button | Fixed | Hidden unless admin |
| P25 | P2 | Offline showed 'Failed to fetch' | Fixed | Plain message |
| P26 | P2 | No page titles, sitemap or share preview | Partly fixed | Titles and share text. No sitemap or preview image (needs your public address and artwork) |
| P27 | P1 | No privacy notice, terms or licence | Not fixed | Legal text and licence are your decision |
| P28 | P2 | next dev rewrote AGENTS.md | Fixed | agentRules: false |
| P29 | P2 | Grammar, preselected YES vote, Escape on phone menu | Fixed |  |
| P30 | P2 | Unprotected main, stale PRs, GitHub Pages, old dev.db in history | Not changed | Repository settings and history are yours to change |
| P31 | P2 | Some settings not passed to the container | Fixed |  |
| P32 | P2 | Weak page security policy | Fixed | Only own scripts, styles, images, connections. Inline scripts are still allowed (no nonces) |

## Checks run on a fresh clone of main (commit 5468ce0)

| Check | Result |
|---|---|
| ruff | pass |
| pytest, SQLite | 91 passed, 5 skipped |
| pytest, PostgreSQL (same code) | 96 passed |
| Alembic up, check, down, up, check (PostgreSQL) | pass |
| pip-audit (CVE-2026-137940 ignored), npm audit | no known vulnerabilities |
| Frontend lint, typecheck, build | pass |
| Browser tests (Chromium) | 10 passed |
| 8 screens at 360, 768, 1440: overflow, axe, console errors | none found |

Not repeated after the fixes: the Docker image build and compose start-up (the compose file was only
validated), backup and restore, Firefox and WebKit. Alembic migrations do not run on SQLite; that was
true before these changes, and SQLite is for local development only.

## Behaviour changes to know about

- Signing out signs out every device.
- Changing or resetting a password revokes that person's API tokens.
- Removing a document erases it; it cannot be recovered except from a backup.
- Archiving a company cannot be undone in the app.
- A committee vote is no longer preselected.

## Decisions still yours

1. Should a company be limited to one open deal?
2. Must the app erase a whole account or firm on request?
3. Privacy notice, terms and licence.
4. Which countries and what real data, and where it is hosted.
5. Test credentials for Claude, email, SSO, CRM and storage so those paths can be proven.

## Ledger

Blocked: 13, Fail: 3, Not checked: 31, Pass: 143, Pass, with limits: 1 (total 191). Rows without a result after fix were last checked at b641ecc.

| ID | Item | Status | Actual at audit | How checked | Result after fix |
|---|---|---|---|---|---|
| E01 | GET /analyses | Pass | as expected | called through the running app; guest call |  |
| E02 | GET /analyses/{analysis_id} | Pass | as expected | called through the running app; guest call |  |
| E03 | GET /analytics | Pass | as expected | called through the running app; guest call |  |
| E04 | GET /analytics/export.csv | Pass | as expected | called through the running app; guest call |  |
| E05 | GET /api/health | Pass | as expected | called through the running app; guest call |  |
| E06 | GET /api/metrics | Not checked | 404 with no METRICS_TOKEN set | called through the running app; guest call |  |
| E07 | GET /api/ready | Pass | as expected | called through the running app; guest call |  |
| E08 | POST /auth/accept | Pass | as expected | called through the running app; guest call |  |
| E09 | GET /auth/config | Pass | as expected | called through the running app; guest call |  |
| E10 | POST /auth/forgot | Blocked | no SMTP server here (returns 503 as designed) | called through the running app; guest call |  |
| E11 | POST /auth/login | Pass, with limits | 5 bad passwords by anyone lock the account for everyone | called through the running app; guest call | P05 documented |
| E12 | POST /auth/logout | Pass | old session cookie still returns 200 afterwards | called through the running app; guest call | P10 fixed |
| E13 | GET /auth/me | Pass | as expected | called through the running app; guest call |  |
| E14 | POST /auth/mfa/disable | Pass | as expected | called through the running app; guest call |  |
| E15 | POST /auth/mfa/enable | Pass | as expected | called through the running app; guest call |  |
| E16 | POST /auth/mfa/setup | Pass | as expected | called through the running app; guest call |  |
| E17 | POST /auth/password | Pass | API tokens keep working | called through the running app; guest call | P11 fixed |
| E18 | POST /auth/signup | Fail | P05 rate limit shared by all users; P12 email taken across firms | called through the running app; guest call | P05 documented; P12 not fixed |
| E19 | GET /auth/sso/callback | Blocked | no identity provider (404 as designed) | called through the running app; guest call |  |
| E20 | GET /auth/sso/start | Blocked | no identity provider (404 as designed) | called through the running app; guest call |  |
| E21 | GET /chunks/{chunk_id} | Pass | as expected | called through the running app; guest call |  |
| E22 | GET /committee | Pass | as expected | called through the running app; guest call |  |
| E23 | GET /companies | Pass | as expected | called through the running app; guest call |  |
| E24 | POST /companies | Pass | NUL byte in name gives 500 | called through the running app; guest call | P04 fixed |
| E25 | GET /companies/export.csv | Pass | as expected | called through the running app; guest call |  |
| E26 | POST /companies/import | Pass | semicolon CSV refused; own export can re-import as duplicate | called through the running app; guest call | P13 fixed |
| E27 | GET /companies/{company_id} | Pass | as expected | called through the running app; guest call |  |
| E28 | PATCH /companies/{company_id} | Pass | as expected | called through the running app; guest call |  |
| E29 | POST /companies/{company_id}/analyses | Pass | model failure saves empty memo as done; crash leaves job stuck | called through the running app; guest call | P16 fixed; P17 fixed |
| E30 | GET /companies/{company_id}/cashflows | Pass | 500 after a mistyped year, permanently | called through the running app; guest call | P01 fixed |
| E31 | POST /companies/{company_id}/cashflows | Pass | year 0025 or 1900 accepted | called through the running app; guest call | P01 fixed |
| E32 | GET /companies/{company_id}/diligence | Pass | as expected | called through the running app; guest call |  |
| E33 | POST /companies/{company_id}/diligence | Pass | as expected | called through the running app; guest call |  |
| E34 | POST /companies/{company_id}/diligence/template | Pass | 8 parallel calls made 16 items | called through the running app; guest call | P08 fixed |
| E35 | GET /companies/{company_id}/documents | Pass | as expected | called through the running app; guest call |  |
| E36 | POST /companies/{company_id}/documents | Pass | 413 on a large file breaks the next request on that proxy connection | called through the running app; guest call | P03 fixed |
| E37 | GET /companies/{company_id}/ic | Pass | as expected | called through the running app; guest call |  |
| E38 | PUT /companies/{company_id}/ic/vote | Pass | as expected | called through the running app; guest call |  |
| E39 | GET /companies/{company_id}/metrics | Pass | as expected | called through the running app; guest call |  |
| E40 | POST /companies/{company_id}/metrics | Pass | as expected | called through the running app; guest call |  |
| E41 | DELETE /companies/{company_id}/report-link | Pass | as expected | called through the running app; guest call |  |
| E42 | POST /companies/{company_id}/report-link | Pass | as expected | called through the running app; guest call |  |
| E43 | POST /copilot | Pass | as expected | called through the running app; guest call |  |
| E44 | GET /dashboard | Pass | 500 after huge deal amounts | called through the running app; guest call | P02 fixed |
| E45 | GET /deals | Pass | as expected | called through the running app; guest call |  |
| E46 | POST /deals | Fail | 1e308 amounts break the dashboard; duplicate deals accepted | called through the running app; guest call | P02 fixed; P09 not changed |
| E47 | PATCH /deals/{deal_id} | Pass | as expected | called through the running app; guest call |  |
| E48 | GET /diligence | Pass | as expected | called through the running app; guest call |  |
| E49 | PATCH /diligence/{item_id} | Pass | as expected | called through the running app; guest call |  |
| E50 | DELETE /documents/{document_id} | Pass | text stays in database, file stays on disk | called through the running app; guest call | P06 fixed |
| E51 | GET /documents/{document_id}/file | Pass | as expected | called through the running app; guest call |  |
| E52 | GET /firm/audit | Pass | as expected | called through the running app; guest call |  |
| E53 | GET /firm/audit/verify | Pass | as expected | called through the running app; guest call |  |
| E54 | GET /firm/members | Pass | as expected | called through the running app; guest call |  |
| E55 | POST /firm/members | Fail | 409 reveals an email used by another firm; blocks that person | called through the running app; guest call | P12 not fixed |
| E56 | DELETE /firm/members/{user_id} | Pass | as expected | called through the running app; guest call |  |
| E57 | PATCH /firm/members/{user_id} | Pass | as expected | called through the running app; guest call |  |
| E58 | DELETE /firm/members/{user_id}/mfa | Pass | as expected | called through the running app; guest call |  |
| E59 | POST /firm/members/{user_id}/reset-link | Pass | as expected | called through the running app; guest call |  |
| E60 | GET /firm/security | Pass | as expected | called through the running app; guest call |  |
| E61 | PUT /firm/security | Pass | as expected | called through the running app; guest call |  |
| E62 | GET /firm/thesis | Pass | as expected | called through the running app; guest call |  |
| E63 | PUT /firm/thesis | Pass | accepts a 100,000 character sector | called through the running app; guest call | P15 fixed |
| E64 | GET /firm/tokens | Pass | as expected | called through the running app; guest call |  |
| E65 | POST /firm/tokens | Pass | as expected | called through the running app; guest call |  |
| E66 | DELETE /firm/tokens/{token_id} | Pass | as expected | called through the running app; guest call |  |
| E67 | POST /inbound/email | Pass | as expected | called through the running app; guest call |  |
| E68 | GET /integrations | Pass | as expected | called through the running app; guest call |  |
| E69 | DELETE /integrations/{provider} | Pass | as expected | called through the running app; guest call |  |
| E70 | PUT /integrations/{provider} | Pass | as expected | called through the running app; guest call |  |
| E71 | POST /integrations/{provider}/sync | Blocked | no CRM token or network (502) | called through the running app; guest call |  |
| E72 | GET /jobs/{job_id} | Pass | as expected | called through the running app; guest call |  |
| E73 | GET /portfolio | Pass | 500 after a mistyped year, permanently | called through the running app; guest call | P01 fixed |
| E74 | POST /report | Pass | gross_margin 5000 accepted | called through the running app; guest call | P14 fixed |
| E75 | POST /report/describe | Pass | as expected | called through the running app; guest call |  |
| E76 | POST /search | Pass | as expected | called through the running app; guest call |  |
| E77 | GET /tasks | Pass | as expected | called through the running app; guest call |  |
| E78 | POST /tasks | Pass | as expected | called through the running app; guest call |  |
| E79 | DELETE /tasks/{task_id} | Pass | as expected | called through the running app; guest call |  |
| E80 | PATCH /tasks/{task_id} | Pass | as expected | called through the running app; guest call |  |
| S01 | / | Pass | clean | Playwright + axe + screenshots |  |
| S02 | /login | Pass | clean | Playwright + axe + screenshots |  |
| S03 | /signup | Pass | clean | Playwright + axe + screenshots |  |
| S04 | /accept | Pass | clean | Playwright + axe + screenshots |  |
| S05 | /forgot | Pass | clean | Playwright + axe + screenshots |  |
| S06 | /report | Pass | raw validation text when the link has no token | Playwright + axe + screenshots | P23 fixed |
| S07 | /how-it-works | Pass | clean | Playwright + axe + screenshots |  |
| S08 | /security | Pass | clean | Playwright + axe + screenshots |  |
| S09 | (404) | Pass | clean | Playwright + axe + screenshots |  |
| S10 | /dashboard | Pass | clean | Playwright + axe + screenshots |  |
| S11 | /dashboard/account | Pass | clean | Playwright + axe + screenshots |  |
| S12 | /dashboard/alerts | Pass | clean | Playwright + axe + screenshots |  |
| S13 | /dashboard/analytics | Pass | clean | Playwright + axe + screenshots |  |
| S14 | /dashboard/committee | Pass | clean | Playwright + axe + screenshots |  |
| S15 | /dashboard/companies | Pass | clean | Playwright + axe + screenshots |  |
| S16 | /dashboard/companies/[id] | Pass | clean | Playwright + axe + screenshots |  |
| S17 | /dashboard/diligence | Pass | clean | Playwright + axe + screenshots |  |
| S18 | /dashboard/memos | Pass | clean | Playwright + axe + screenshots |  |
| S19 | /dashboard/memos/[id] | Pass | clean | Playwright + axe + screenshots |  |
| S20 | /dashboard/pipeline | Pass | deal amount cannot be edited | Playwright + axe + screenshots | P19 fixed |
| S21 | /dashboard/portfolio | Pass | holdings table unreadable at 360px | Playwright + axe + screenshots | P22 fixed |
| S22 | /dashboard/search | Pass | clean | Playwright + axe + screenshots |  |
| S23 | /dashboard/settings | Pass | viewer sees an enabled Save thesis button | Playwright + axe + screenshots | P24 fixed |
| S24 | /dashboard/tasks | Pass | offline shows 'Failed to fetch' | Playwright + axe + screenshots | P25 fixed |
| S25 | error page (error.tsx) | Not checked | prop name matches docs; never triggered | read Next docs only |  |
| S26 | /api/v1 proxy route | Pass | fails the next request after a 500/413 | all web calls | P03 fixed |
| B01 | sign up | Pass | works | clicked in e2e or audit run |  |
| B02 | sign in | Pass | works | clicked in e2e or audit run |  |
| B03 | sign out | Pass | works | clicked in e2e or audit run |  |
| B04 | accept invite | Pass | works | clicked in e2e or audit run |  |
| B05 | save thesis | Pass | works | clicked in e2e or audit run |  |
| B06 | add company | Pass | works | clicked in e2e or audit run |  |
| B07 | open company | Pass | works | clicked in e2e or audit run |  |
| B08 | upload file | Pass | works | clicked in e2e or audit run |  |
| B09 | run analysis | Pass | works | clicked in e2e or audit run |  |
| B10 | ask copilot | Pass | works | clicked in e2e or audit run |  |
| B11 | add checklist | Pass | works | clicked in e2e or audit run |  |
| B12 | set checklist status | Pass | works | clicked in e2e or audit run |  |
| B13 | record metric | Pass | works | clicked in e2e or audit run |  |
| B14 | book cash flow | Pass | works | clicked in e2e or audit run |  |
| B15 | add deal | Pass | works | clicked in e2e or audit run |  |
| B16 | move deal stage | Pass | works | clicked in e2e or audit run |  |
| B17 | cast vote | Pass | works | clicked in e2e or audit run |  |
| B18 | create task | Pass | works | clicked in e2e or audit run |  |
| B19 | delete task | Pass | works | clicked in e2e or audit run |  |
| B20 | add member | Pass | works | clicked in e2e or audit run |  |
| B21 | change role | Pass | works | clicked in e2e or audit run |  |
| B22 | set up 2FA | Pass | works | clicked in e2e or audit run |  |
| B23 | verify audit | Pass | works | clicked in e2e or audit run |  |
| B24 | require-2FA checkbox | Pass | works | clicked in e2e or audit run |  |
| B25 | create API token | Pass | works | clicked in e2e or audit run |  |
| B26 | send numbers (report link) | Pass | works | clicked in e2e or audit run |  |
| B27 | company tabs | Pass | works | clicked in e2e or audit run |  |
| B28 | phone menu open | Pass | works | clicked in e2e or audit run |  |
| B29 | import spreadsheet | Not checked | not clicked in any browser run | not clicked |  |
| B30 | save company edits | Not checked | not clicked in any browser run | not clicked |  |
| B31 | remove document | Not checked | not clicked in any browser run | not clicked |  |
| B32 | show in source | Not checked | not clicked in any browser run | not clicked |  |
| B33 | download memo | Not checked | not clicked in any browser run | not clicked |  |
| B34 | export companies CSV | Not checked | not clicked in any browser run | not clicked |  |
| B35 | export analytics CSV | Not checked | not clicked in any browser run | not clicked |  |
| B36 | new reporting link from button | Not checked | not clicked in any browser run | not clicked |  |
| B37 | turn off link | Not checked | not clicked in any browser run | not clicked |  |
| B38 | add diligence item | Not checked | not clicked in any browser run | not clicked |  |
| B39 | change task status | Not checked | not clicked in any browser run | not clicked |  |
| B40 | search passages | Not checked | not clicked in any browser run | not clicked |  |
| B41 | alert filters | Not checked | not clicked in any browser run | not clicked |  |
| B42 | pagination buttons | Not checked | not clicked in any browser run | not clicked |  |
| B43 | analytics date and sector filters | Not checked | not clicked in any browser run | not clicked |  |
| B44 | change password | Not checked | not clicked in any browser run | not clicked |  |
| B45 | turn off 2FA | Not checked | not clicked in any browser run | not clicked |  |
| B46 | forgot password send | Not checked | not clicked in any browser run | not clicked |  |
| B47 | reset link for member | Not checked | not clicked in any browser run | not clicked |  |
| B48 | remove member | Not checked | not clicked in any browser run | not clicked |  |
| B49 | revoke token | Not checked | not clicked in any browser run | not clicked |  |
| B50 | connect/sync/disconnect CRM | Not checked | not clicked in any browser run | not clicked |  |
| B51 | SSO sign-in | Not checked | not clicked in any browser run | not clicked |  |
| B52 | error page retry | Not checked | not clicked in any browser run | not clicked |  |
| J1 | job: index_document | Pass | txt ok, broken/empty files marked failed | uploads; pytest |  |
| J2 | job: analyse_company | Pass | empty memo saved as done; stuck 'running' after crash; one worker blocks all firms (25s) | fake model: good/bad key/refusal/garbage/unreachable/kill -9 | P16 fixed; P17 fixed; P18 fixed |
| F1 | txt | Pass | uploaded and searched | upload |  |
| F2 | csv (comma) | Pass | ok; latin-1 refused (P13) | upload |  |
| F3 | pdf with text | Pass | pytest | upload |  |
| F4 | scanned pdf (OCR) | Pass | pytest with tesseract installed | upload |  |
| F5 | docx | Pass | pytest | upload |  |
| F6 | xlsx | Pass | pytest | upload |  |
| F7 | md | Not checked | no upload done | upload |  |
| F8 | eml (email intake) | Pass | sent to /inbound/email | upload |  |
| F9 | oversize, .exe, traversal name | Pass | 413 / 415 / cleaned | upload |  |
| C01 | pytest / ruff | Pass | 74 passed on Postgres; ruff clean | run |  |
| C02 | eslint / tsc / next build | Pass | clean | run |  |
| C03 | playwright e2e (8) | Pass | 3 runs | run |  |
| C04 | docker compose quickstart | Pass | with sandbox-only proxy changes; image built without tesseract | run |  |
| C05 | backup.sh + restore.sh | Pass | counts equal before and after | run |  |
| C06 | alembic up/down/up, check | Pass | no drift | run |  |
| C07 | README developer steps | Pass | fresh clone; demo login works | run |  |
| C08 | GitHub Actions CI | Pass | green on main at b641ecc (read, not run by me) | run |  |
| C09 | app.seed | Pass | demo data present | run |  |
| C10 | app.backfill | Blocked | needs VOYAGE_API_KEY | run |  |
| C11 | backend/eval/run.py | Blocked | needs real Claude key | run |  |
| C12 | Caddy TLS compose | Not checked | needs a domain | run |  |
| C13 | k8s manifests | Not checked | no cluster; marked untested | run |  |
| C14 | infra (terraform) | Not checked | no cloud account; marked untested | run |  |
| C15 | GitHub Pages workflow | Not checked | API blocked; open repo Settings > Pages | run |  |
| X1 | Claude API (real) | Blocked | no key; only a local fake was used | - |  |
| X2 | Voyage | Blocked | no key | - |  |
| X3 | SMTP | Blocked | no server | - |  |
| X4 | OIDC provider | Blocked | none | - |  |
| X5 | HubSpot | Blocked | no token | - |  |
| X6 | Affinity | Blocked | no token | - |  |
| X7 | S3 | Blocked | no bucket | - |  |
