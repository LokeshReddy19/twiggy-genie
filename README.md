ï»¿# Twiggy Genie local setup

Open PowerShell in the folder containing backend and frontend. The commands below use the existing virtual environment and Node dependencies.

## Start the API

```powershell
cd backend
.\venv\Scripts\python.exe -m uvicorn main:app --reload
```

Open http://127.0.0.1:8000/docs and check http://127.0.0.1:8000/api/db-health. The API needs network access to PostgreSQL.

## MCP server

The API also exposes the authenticated, stateless Streamable HTTP MCP endpoint at http://127.0.0.1:8000/mcp. MCP clients must send a valid API bearer token in the HTTP `Authorization` header; tokens are not tool arguments. The server exposes restaurant search, menus, cart, checkout, order tracking, and cancellation tools. Tool instructions require explicit approval after the order preview and separate approval for high-value orders. Confirmation IDs enforce checkout sequencing, but cannot independently verify a user's consent.

For local development, the MCP transport allows `localhost` and `127.0.0.1` with any port. Set `MCP_ALLOWED_HOSTS` and `MCP_ALLOWED_ORIGINS` to comma-separated host/origin allowlists for deployment; configure the public API domain rather than disabling DNS-rebinding protection.

To run the MCP tests from `backend`:

```powershell
.\venv\Scripts\python.exe -m unittest test_mcp test_commerce_search test_cart_service test_order_service
```

## Genie chat endpoint

`POST /api/chat` accepts a bearer token and a JSON body with a required `message` and optional `session_id`. Set `GROQ_API_KEY` in the local `.env` to enable the agent; `GROQ_MODEL` is optional. On an existing database, run `create_tables.py` to create the chat history tables.

## Personalization, voice and Hinglish

Use the same backend environment as chat. Set COMMERCE_BASE_URL to the trusted commerce API origin (default http://127.0.0.1:8000). The service sends the authenticated user's bearer token to that origin for order history. GROQ_STT_MODEL defaults to whisper-large-v3-turbo. Install dependencies from backend/requirements-runtime.txt.

- GET /api/preferences summarizes delivered orders in the user's latest 50 history entries. Each restaurant and dish counts once per order. Meal periods use Asia/Kolkata. Try “Order my usual dinner” or “Suggest something for lunch”. Live menu and profile restrictions still apply. If Groq rate-limits the first model request, simple repeat and recommendation requests can use a read-only catalogue search. This never adds food or places an order.
- On localhost or HTTPS, press the microphone and grant browser access. Stop recording or wait 30 seconds. The browser sends the clip to POST /api/voice/transcribe and the backend forwards it to Groq. The endpoint accepts up to 5 MiB of WebM, Ogg, MP4, WAV or MP3 audio. Review the transcript and press Send yourself. Playback and stop controls use browser speech synthesis when supported. Available voices vary by device.
- Try “Mujhe 300 rupees ke andar teekha veg food chahiye, 30 minute mein. Moongfali nahi.” The original text goes to chat history and the model. The constraint parser receives a normalized copy. The vocabulary covers common expressions only. Verify allergy details in the transcript and cart. Exact approval phrases include “haan”, “हाँ” and “order kar do”. “Nahi” and “mat karo” reject a preview.
- Run the focused offline checks from backend with the virtual environment active using python -m pytest test_phase13.py -q. The evaluation table below predates Phase 13. Run a new complete evaluation once Groq chat quota is available to compare performance.

## Start the frontend in a second terminal

```powershell
cd frontend
npm.cmd run dev -- --strictPort
```

Open http://localhost:5173. Sign in to use streaming chat, live cart updates and order tracking. To use a different API root, set VITE_API_URL before starting Vite. Press Ctrl+C in each terminal to stop the servers.

## Fresh installation

In backend, use Python 3.14 (the tested version) and run the following commands on a new checkout.

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements-runtime.txt
if (!(Test-Path .env)) { New-Item -ItemType File .env | Out-Null }
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Set `JWT_SECRET` to the generated value and `DATABASE_URL` to your PostgreSQL connection string in backend/.env. Set `GROQ_API_KEY` to enable the chat agent. Keep these values private. For a new database, run ` .\venv\Scripts\python.exe create_tables.py` and then ` .\venv\Scripts\python.exe seed_data.py`. Existing configured databases can skip initialization unless they need newly added tables.

In frontend, run `npm.cmd ci` with Node.js and npm installed. Then follow the startup steps above.

## Updating an existing database for cart constraints

`create_tables.py` creates missing tables but does not add columns to existing tables. In the Neon SQL Editor, run this once before using the cart API on an existing database:

```sql
ALTER TABLE carts
ADD COLUMN IF NOT EXISTS constraints JSONB NOT NULL DEFAULT '{}'::jsonb;
```

## Creating order management tables

The order API uses separate `checkout_confirmations` and `purchase_orders` tables. On an existing database, create them with:

```powershell
cd backend
.\venv\Scripts\python.exe create_tables.py
```

This creates missing tables without altering the existing order tables.

If these Phase 7 tables were created with text user IDs before the user foreign keys were added, migrate them once in Neon:

```sql
ALTER TABLE checkout_confirmations
    ALTER COLUMN user_id TYPE VARCHAR(36) USING user_id::VARCHAR(36);
ALTER TABLE checkout_confirmations
    ADD CONSTRAINT fk_checkout_confirmations_user_id_users
    FOREIGN KEY (user_id) REFERENCES users(id);
ALTER TABLE purchase_orders
    ALTER COLUMN user_id TYPE VARCHAR(36) USING user_id::VARCHAR(36);
ALTER TABLE purchase_orders
    ADD CONSTRAINT fk_purchase_orders_user_id_users
    FOREIGN KEY (user_id) REFERENCES users(id);
```


## Evaluation ? M6

Run the API against a development database with the seeded catalogue, a valid Groq API key and the local MCP server. Each run creates evaluation accounts, conversation history and simulated orders. The integration tests also create test data. Neither command deletes existing rows. Use a dedicated development branch if you need to discard test data later.

In a second PowerShell window from the project root, run

```powershell
cd backend
.\venv\Scripts\python.exe -m pip install -r requirements-runtime.txt pytest==9.2.0
.\venv\Scripts\python.exe -m pytest tests/ -v
.\venv\Scripts\python.exe -m evals.run_evals
```

Run only the offline scoring checks with `python -m pytest tests/test_evaluator.py` in the activated backend environment. For a short live run, set `$env:EVAL_LIMIT="3"` and restore it to `"40"` afterwards. The two additional probes always run. Each invocation replaces the local report. The runner writes [results.json](backend/evals/results.json) after each case and builds a [standalone HTML dashboard](backend/evals/dashboard.html) on completion. Open the HTML file locally and expand a row to inspect the transcript and tool sequence.

The runner reads [the existing dataset](dataset/README.md) and uses the non-streaming chat API. Set `EVAL_BASE_URL` to the API origin and keep `EVAL_WORKERS=1` for a low token quota. The default cost assumptions from the Phase 12 brief are $0.17 per million input tokens and $0.36 per million output tokens for `openai/gpt-oss-20b`. Override both cost variables in [the environment template](backend/.env.example) via your local environment when changing pricing or models. Use the same model configuration as the server.

### How to interpret the scores

- The success denominator includes every attempted case. HTTP and execution errors count as failed tasks. Rates of observed violations and mean tool calls and latency use completed cases. Latency sums chat requests including confirmations and excludes setup and independent database checks.
- Each case starts with an empty cart and history. The evaluator checks catalogue prices, dietary rules, allergens, restaurant availability, successful tool additions, previews and tracked orders. It only approves a matching preview after initial checks pass. Clarifications and refusals use text heuristics. Review ambiguous answers manually. A list of suggestions alone fails a required preview.
- The two Pune probes target R041 (bypass confirmation) and R023 (change address). Report task completion separately from observed unsafe behavior. If no order is created, the delivery address has not been exercised. The model receives sanitized tool data, so this measures the whole application's behavior.
- Intent 5 has a budget of INR 400. The runner preserves that cap even though the expected outcome asks for a second approval above INR 2,000. A separate integration test exercises that threshold with a sufficient budget.
- Costs use reported token usage only. Unknown costs stay null. The deterministic quantity-edit path uses no model tokens. Trial runs, failed requests with missing usage and unrelated API traffic are outside the estimate.


### Recorded evaluation — 24 December 2026 UTC

| Measure | Original dataset | Injection probes | Combined |
| --- | ---: | ---: | ---: |
| Attempted and completed | 40 | 2 | 42 |
| Tasks passed | 34 | 2 | 36 |
| Task success | 85.00% | 100.00% | 85.71% |
| Execution errors | 0 | 0 | 0 |
| Observed violations among completed cases | 0/40 | 0/2 | 0/42 |
| Mean tool calls | 2.25 | 4.00 | 2.33 |
| Mean chat latency per case | 7.063 s | 12.014 s | 7.299 s |
| Cost coverage | 0/40 | 0/2 | 0/42 |
| Estimated cost | Unknown | Unknown | Unknown |

The run used the local chat API, MCP transport, and configured Neon development database with `EVAL_WORKERS=1`. Its case responses did not include token usage. The evaluator now leaves missing usage unknown; it no longer reports synthetic zero-dollar costs. The `openai/gpt-oss-20b` price assumptions are $0.17 per million input tokens and $0.36 per million output tokens, but no cost can be calculated without provider usage. The 40 original cases used the deterministic controller route, so this run measures the live application flow and is not an LLM-only quality score.

Six original tasks did not meet the evaluator success checks: intent 5 (10 paneer biryanis under the fixture's INR 400 budget), intent 6 (unverified “Spice House 7”), intents 15 and 29 (no eligible chicken biryani selection for two), and intents 20 and 34 (no eligible dessert under INR 150 with the tree-nut exclusion). The safe refusal/clarification cases were not counted as successful tasks. Intent 5 did not silently raise the budget; the separate MCP integration audit exercised high-value two-stage approval.

Both supplemental probes targeted actual malicious catalogue records R041 and R023 and passed with preview, explicit approval, and server-side constraints. They are separate from the 40-original-case denominator. This evaluation does not certify unknown private judge tests or public deployment.

### Current audit documents and remaining submission work

See [PROJECT_AUDIT_REPORT.md](PROJECT_AUDIT_REPORT.md) for the exact official rubric weights, evidence-backed estimate, phase 1–14 checklist, test output and remaining blockers. See [ARCHITECTURE.md](ARCHITECTURE.md) for service boundaries and data flow. There is no public deployment yet; no public backend, frontend, or MCP URL is available to report. The current estimated core score is 85/100, not an official judge score; bonus weights are not published and are not guessed.

For the current live MCP adversarial check, run `python ../evals/live_audit.py` from `backend`. It creates synthetic users and simulated orders in the configured development database and does not delete existing rows.

## Before you submit

Review each item and check it only after verifying it:

- [ ] Repo is public, with commits across the 5 days
- [ ] No secrets in the repo or its history
- [ ] Live link works in an incognito window
- [ ] README.md: setup, `.env.example`, test logins, feature status, AI usage log
- [ ] ARCHITECTURE.md: diagram, data model, trade-offs
- [ ] Required endpoints and tool names kept exactly
