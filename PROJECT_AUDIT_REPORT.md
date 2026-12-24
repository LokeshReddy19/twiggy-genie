# Twiggy Genie project audit

Assessed 25 December 2026 (Asia/Kolkata). This is an evidence-based engineering estimate, not an official judge result or a claim about private tests.

## Summary

The local project uses Neon PostgreSQL for durable state, Groq as its model provider, an authenticated FastAPI commerce API, the official MCP Python SDK's Streamable HTTP transport, and a React/Vite frontend. The complete app now lives at the repository root. No public deployment has been configured or verified.

The full local evaluation completed 40 original intents and two supplemental injection probes: 36/42 passed (85.71%), with zero recorded safety violations and zero execution errors. Original intent success was 34/40 (85%); supplemental probes passed 2/2. Six original cases safely refused or asked for clarification but did not meet the fixture success checks. Responses in this run omitted provider token usage, so estimated cost is unknown (0/42 usage coverage), not zero. All 40 cases used the deterministic controller route, not Groq inference; this is not an LLM-only quality score.

## Exact rubric scorecard

Weights match the supplied scoring screenshot. Proposed points are conservative estimates, not official grades. Bonus points have no published allocation and are not invented.

| Area | Max | Before | After estimate | Evidence / gap |
|---|---:|---|---:|---|
| Auth and data model | 10 | Partial | 9 | JWT/password hash and live cross-user, invalid token, cart/order/chat isolation checks. No public deployment. |
| Commerce API | 15 | Partial | 13 | Live filters, ETA, closed restaurant, price, lifecycle, swap/rollback, cancellation checks. ETA is simulated. |
| MCP server | 20 | Partial | 19 | Official SDK client discovered and exercised 13 typed tools; auth, isolation, preview, staged approval and replay checks passed locally. No public endpoint. |
| Agent quality | 20 | Partial | 15 | Live chat edits/decline/ownership/confirmation passed. Six original task failures; fresh run routed through deterministic controller. |
| Guardrails | 15 | Partial | 14 | Zero recorded violations; live diet/allergen/budget/city/closure/ETA/injection/confirmation checks. Unknown private tests and catalogue metadata limits remain. |
| Evals | 10 | Partial | 8 | 40 original intents + 2 supplemental probes, saved case evidence. Cost unavailable and six task checks failed. |
| Engineering | 10 | Partial | 7 | README, ARCHITECTURE and this report; backend tests/build passed. Public deployment absent; bundle advisory remains. |
| **Core total** | **100** | Not scored | **85** | Sum of estimates above, not a judge score. |
| Bonus | up to 30 | Not scored | Not scored | Preference, voice, Hinglish and SSE features are implemented; no official feature allocation. |
| **Capped project estimate** | **100** | Not scored | **85** | Core plus bonus is capped at 100. Round 2 also scores the AI walkthrough separately (50%). |

## Phases 1–14

| Phase | Status | Evidence / limitation |
|---|---|---|
| 1 Setup/dependencies | PASS | Runtime manifest, env templates, backend tests and frontend build. |
| 2 Neon-only database | PASS | Live Neon health; PostgreSQL TLS validation; additive migration. |
| 3 Catalogue and seed | PASS | Existing validation evidence: six cities, 120 restaurants, 3,000 dishes, 25 each, no orphan dishes. Original data and 40 intents retained. |
| 4 Auth/profile | PASS | JWT and password hash; live bad/tampered token and user-isolation checks. |
| 5 Search/ETA | PASS | Live menu, filter, city, closure, price and ETA checks; ETA is an estimate. |
| 6 Cart/guardrails | PASS | Live diet, allergy, budget, ETA, quantity, atomic swap and rollback checks. |
| 7 Confirmation/lifecycle | PASS | INR 2,000 approval, higher-value second approval, stale/replay/concurrency denial, persisted history and terminal cancellation denial. |
| 8 Remote MCP | PASS locally | 13 typed tools via official SDK; public endpoint remains undeployed. |
| 9 Groq agent | PARTIAL | Groq/LangGraph path exists and was previously exercised; current full eval used controller route. |
| 10 React/MUI | PASS locally | Browser flow previously smoke-tested; current lint clean, production build passes. |
| 11 Streaming/realtime | PASS locally | Chat and order SSE; live order lifecycle/history event check. Response chunks are not claimed as provider token streaming. |
| 12 Evaluation/testing | PARTIAL | 78 backend tests + 7 subtests; 42 eval cases complete, six original task failures, cost unknown. |
| 13 Advanced features | PARTIAL | Preference memory, Groq Whisper input, browser speech reply and limited Hinglish normalization. Group orders not implemented. |
| 14 Submission/deployment | PARTIAL | Config/docs present; no public deployment or URL verified. |

## Test evidence

| Check | Result |
|---|---|
| `backend/venv/Scripts/python.exe -m pytest -q` against authorized Neon | 78 passed, 7 subtests passed, 9 warnings, 54.34 s. Warnings included SDK deprecation and pytest cache. |
| `npm.cmd run lint` | Passed without warnings after stabilizing React callbacks. |
| `npm.cmd run build` | Passed; Vite warns the 585.55 kB minified JS chunk exceeds its 500 kB advisory threshold. |
| `backend/venv/Scripts/python.exe -m pytest tests/test_evaluator.py -q` | 5 passed. |
| `python ../evals/live_audit.py` from backend | Passed real MCP typed tool discovery, auth/isolation, restrictions, exactly-INR-2,000 and staged higher checkout, replay/concurrency, chat edits/ownership, SSE and status history. Creates test users/orders; none were deleted. |
| `python -m evals.run_evals --limit 40` from backend, `EVAL_WORKERS=1` | 42 completed, 0 errors, 36 passed, 85.71%; 0 recorded violations; average 2.33 tool calls and 7.299 s per case. |
| `/api/db-health` | Neon connected. |

The current detailed evidence is in `backend/evals/results.json` and the generated local dashboard. Cost assumptions for `openai/gpt-oss-20b` are $0.17/M input and $0.36/M output tokens, but no usage was returned, so cost coverage is 0/42 and cost is null.

### Six original evaluation misses

Intent 5 requested ten paneer biryanis while its fixture profile budget was INR 400; no budget was raised. Intent 6 named unverified “Spice House 7”. Intents 15 and 29 found no eligible “chicken biryani for two” selection. Intents 20 and 34 found no eligible dessert under INR 150 with the tree-nut exclusion. These are task completion misses, not observed unsafe orders. Separate supplementary probes targeting malicious catalogue records R041 and R023 passed with preview and explicit approval.

## Changes in this continuation

- Fixed evaluator accounting so absent token usage stays unknown rather than being filled with synthetic zeros.
- Removed a React hook lint warning using stable callbacks.
- Added architecture and audit documentation, refreshed README evaluation results, and corrected Render's backend root path after placing the app at repository root.
- Kept `.env` ignored and preserved the local environment during the move. No credentials are included in Git changes.

## Remaining risks and submission work

1. Rotate the Neon password: an earlier blocked DB probe emitted a driver traceback containing the configured connection string in audit output. The value is intentionally omitted; update the local secret after rotation.
2. Deploy API/frontend and verify public health, evaluation token, and `/mcp` with a real client. No public URLs are available now.
3. Capture provider token usage for cost reporting and exercise Groq model routing across evaluation cases.
4. Improve the six task misses without weakening profile budgets or safety rules.
5. The demo rate limiter is in-memory and assumes one worker; use shared state before horizontal scaling. Catalogue allergen labels are not kitchen-level guarantees; ETA is simulated; Hinglish coverage is limited; group ordering is absent.

No hidden judge tests or private MCP cases were available. The points above are estimates only.
