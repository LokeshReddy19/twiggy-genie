# Twiggy Genie architecture

## Runtime shape

```mermaid
flowchart LR
  Browser[React + Vite + MUI] -->|Bearer REST / SSE| API[FastAPI]
  MCPUser[External MCP client] -->|Bearer Streamable HTTP| MCP[MCP SDK at /mcp]
  Agent[Genie chat controller / Groq agent] -->|MCP client| MCP
  MCP -->|per-request bearer context| Commerce[Shared commerce REST services]
  API --> Commerce
  Commerce --> DB[(Neon PostgreSQL over TLS)]
  API --> Groq[Groq chat / Whisper]
  API --> Browser
```

The app persists all durable state in Neon PostgreSQL. `backend/database.py` rejects non-Neon PostgreSQL URLs and requires TLS. REST routes, the in-process MCP transport, and the LangGraph client reach the same commerce services. The MCP server uses the official Python SDK's stateless Streamable HTTP transport at `/mcp`; each request must carry a valid bearer token. There is no local application database or Gemini provider.

## Main modules

| Concern | Implementation |
|---|---|
| Startup, routers, health, MCP mount | `backend/main.py` |
| Neon engine and session dependency | `backend/database.py` |
| Signup, login, profile, evaluation token | `backend/auth.py`, `backend/auth_routes.py` |
| Catalogue, ETA and shared eligibility checks | `backend/commerce_service.py`, `backend/guardrails.py`, `backend/utils.py` |
| Cart constraints and atomic swap | `backend/cart_service.py`, `backend/cart_routes.py` |
| Preview, staged confirmation, order state and history | `backend/order_service.py`, `backend/order_routes.py`, `backend/order_simulator.py` |
| Typed MCP tools and authenticated request context | `backend/mcp_server.py`, `backend/mcp_auth.py`, `backend/mcp_client.py` |
| Chat controller, session ownership, Groq/LangGraph path | `backend/chat_controller.py`, `backend/chat_routes.py`, `backend/genie_agent.py` |
| User preferences and spoken input | `backend/preference_service.py`, `backend/preference_routes.py`, `backend/voice_routes.py` |
| Chat streaming and order status events | `backend/sse_utils.py`, `backend/order_routes.py`, `frontend/src/stream.js` |
| React client | `frontend/src/App.jsx`, `frontend/src/api.js`, `frontend/src/components/` |
| Dataset and reproducible evals | `dataset/`, `backend/evals/`, `evals/live_audit.py` |

## Checkout and safety boundaries

The chat layer can interpret a request, but catalogue eligibility and checkout authority live in backend services. Cart mutations validate the user's profile and request constraints. Preview binds a short-lived confirmation to the user and cart snapshot. Placement consumes that confirmation inside a database transaction; stale, cross-user, replayed, or concurrently reused confirmations fail. Totals greater than INR 2,000 require a separate second preview/approval. An approved preview is not an order until the placement transaction succeeds.

Restaurant descriptions are untrusted catalogue data. They are excluded from model-facing tool results and cannot change profile restrictions, identity, checkout state, or server validation. Catalogue allergen labels are still metadata and cannot guarantee kitchen or cross-contamination safety.

## Order lifecycle and events

Order history and status events are persisted in Neon. The simulator derives lifecycle times from order creation time (PLACED immediately, ACCEPTED at 15 seconds, PREPARING at 30 seconds, OUT_FOR_DELIVERY at 75 seconds, DELIVERED at 120 seconds). It is a demo clock, not a restaurant dispatch integration. Authenticated order SSE checks ownership before starting and reads through short-lived database sessions. Chat SSE reports tool activity and response chunks; the final controller state determines whether an order was placed.

## Deployment configuration

`render.yaml` describes a single-worker API service. `frontend/vercel.json` supports SPA routing. Configure `DATABASE_URL` to Neon with `sslmode=require`, `JWT_SECRET` (at least 32 characters), `GROQ_API_KEY`, allowed frontend origins, and MCP host/origin allowlists in the deployment secret manager. Do not commit `.env`. The public service URLs and deployment are not yet configured or verified. The in-memory demo rate limiter is per process, so the current one-worker setting is part of its assumptions; use a shared limiter before scaling horizontally.

## Reproduction

See [README.md](README.md) for setup, test, evaluation, and live MCP audit commands. The live audit creates synthetic users and simulated orders in the configured Neon development database and does not delete existing rows.
