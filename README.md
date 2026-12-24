# SupportOps

Customer chat reads live order records, changes pending orders, records simulated refunds and hands risky requests to a manager. A reviewer can see the exact action, approve or reject it, and inspect every tool receipt on the ticket.

| Screen | Local URL | Live URL |
| --- | --- | --- |
| Customer chat | [localhost:3000/chat](http://localhost:3000/chat) | [support-ops-ai-agent-alchemist-digi.vercel.app/chat](https://support-ops-ai-agent-alchemist-digi.vercel.app/chat) |
| Landing page | [localhost:3000](http://localhost:3000) | [support-ops-ai-agent-alchemist-digi.vercel.app](https://support-ops-ai-agent-alchemist-digi.vercel.app) |
| Manager login, approvals and ticket traces | [localhost:3000/admin](http://localhost:3000/admin) | [support-ops-ai-agent-alchemist-digi.vercel.app/admin](https://support-ops-ai-agent-alchemist-digi.vercel.app/admin) |
| Interactive REST API | [localhost:8100/docs](http://localhost:8100/docs) | [supportops-ai-agentalchemistdigitalsolution-production.up.railway.app/docs](https://supportops-ai-agentalchemistdigitalsolution-production.up.railway.app/docs) |

## Run locally

Use Python 3.12, Node 22, and a UTF-8 PostgreSQL database. A Supabase project also works. For a local database with Docker, run the following once from the repository root. The database data stays in the named volume.

```sh
docker run --name supportops-db -p 127.0.0.1:5433:5432 \
  -e POSTGRES_DB=supportops -e POSTGRES_PASSWORD=local-demo-only \
  -v supportops-data:/var/lib/postgresql/data -d postgres:16
```

1. Create `backend/.env` from [.env.example](.env.example) on a fresh checkout. For the Docker example set `DATABASE_URL=postgresql://postgres:local-demo-only@localhost:5433/supportops`. Generate separate values for `SESSION_SECRET` and `ADMIN_API_KEY` with `openssl rand -hex 32`. Use the latter to unlock the manager screen.
2. Set `AGENT_MODE=gemini`, `GEMINI_API_KEY`, and a Flash model available to your account in `GEMINI_MODEL` for natural-language tool calling. Set `AGENT_MODE=demo` to use the local command parser with the same graph, tools, database, and approval policies. Examples below work in demo mode.
3. Apply the schema, install the backend, seed the database, and start the API. Run the following from the repository root. For Supabase, run the contents of `supabase/schema.sql` in its SQL editor in place of the Docker command.

```sh
docker exec -i supportops-db psql -v ON_ERROR_STOP=1 -U postgres -d supportops < supabase/schema.sql
cd backend
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m dotenv -f .env run -- python ../supabase/seed.py
uvicorn index:app --host 127.0.0.1 --port 8100
```

In another terminal, start the frontend from the repository root.

```sh
cd frontend
npm ci
npm run dev
```

The default API origin is `http://localhost:8100`. To override it, set `NEXT_PUBLIC_API_URL` in `frontend/.env.local` before building. Set the backend's `FRONTEND_URL` to the exact browser origin. A production frontend build uses `npm run build && npm start`.

## Try the workflow

Select a demo customer, pick an order, then send a quick action or type a request. The identity picker is for synthetic accounts. Production customer authentication would use Supabase Auth and verified roles. The public roster exposes only demo names, tiers and IDs. Customer sessions are signed, expire after four hours and restrict order queries to the selected account.

| Customer | Request | Expected on a fresh seed |
| --- | --- | --- |
| Ali | `Track order #1001` | Delivered headphones, $80 |
| Ali | `Refund order #1001, the left side is broken.` | Manager approval for $80 |
| Ali | `Change address for order #1002 to 55 Pine Street` | Pending order updated |
| Ali | `Cancel order #1002` | $12 pending order cancelled |
| Omar | `Refund order #1004, item arrived damaged` | $49.99 simulated refund |
| Maya | `Refund order #1005, item arrived damaged` | $50 goes to approval |
| Sara | `Refund order #1007, item arrived damaged` | Repeat refund goes to approval |
| Noor | `Refund order #1008, item arrived damaged` | Disputed order goes to approval |
| Maya | `Refund order #1010, item arrived damaged` | Delivery outside 30 days refused |
| Ali | `Track order #1004` | Ownership check refuses the lookup |
| Ali | `Escalate order #1003` | Human handoff appears in Tickets |

For a partial refund, try `Refund $20 for order #1001, item arrived damaged`. Refund requests require a customer-supplied reason. A non-receipt report for a delivered order opens or upgrades a high-priority escalation and requires manager review for subsequent eligible refunds. Full refunds use the remaining paid balance. Earlier refunds count toward the $50 threshold. Re-running the seed preserves changes. Seed dates use the day of first insertion.

In the admin panel, review the exact tool arguments and reason before choosing **Approve** or **Reject**. Approving locks the request, checks current ownership, status and balance, and commits the action, decision and trace together. Duplicate decisions return HTTP 409. The customer view refreshes reviewed tickets automatically. The admin key stays in page memory until logout or reload.

## Implementation

- **Next.js and TypeScript** implement the five prototype screens. The browser calls FastAPI for identities, order cards, chat history, approvals and ticket traces.
- **FastAPI, Pydantic and LangGraph** bind five LangChain tools to the signed session. The Gemini path takes up to four tool steps and stops after a write. Customer-facing facts come from server-formatted receipts. Model failure rolls back in-flight actions and preserves the ticket with an error reply.
- **PostgreSQL** stores orders, tickets, action logs, approvals, refunds, refund attempts, escalations and rate limits. A customer-level lock serializes refund risk decisions across orders. Each chat send has a request UUID for retry safety.
- **Supabase** hosts the same PostgreSQL schema with row-level security enabled. The backend can use supabase-py for the demo roster. Transactional operations use psycopg with the pooler URL so policy rechecks and writes share a transaction.

## Tests

From `backend/`, activate the virtual environment and set `TEST_DATABASE_URL` to a disposable PostgreSQL database where the test user can create schemas. Each integration case creates, seeds and removes its own schema.

```sh
export TEST_DATABASE_URL='postgresql://postgres:local-demo-only@localhost:5433/supportops'
python -m pytest -q
```

The suite covers session and admin roles, ownership, delivery and amount boundaries, duplicate approvals, concurrent execution, stale approvals, retry safety, rate limits, injection filtering and provider failure. Twelve DeepEval cases compare the actual tool sequence, final reply, supporting receipts and policy outcome. The default suite uses demo mode and a separate simulated Gemini transport test. To evaluate a configured live Gemini model, run `EVAL_AGENT_MODE=gemini python -m pytest tests/test_evaluations.py -q`.

## Deployment (Railway backend + Vercel frontend)

The FastAPI backend runs on **Railway** and the Next.js frontend runs on **Vercel**, backed by **Supabase** PostgreSQL. Apply `supabase/schema.sql` and run `supabase/seed.py` (or `supabase/seed.sql`) against your Supabase project before deploying.

| Service | Host | Root Directory | Setup & Environment Variables | Live URL |
| --- | --- | --- | --- | --- |
| Backend (FastAPI) | Railway | `/backend` | Start command: `uvicorn index:app --host 0.0.0.0 --port 8080` (with public networking targeting port `8080`). Variables: `DATABASE_URL` (Supabase transaction pooler on port `6543`), `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `ADMIN_API_KEY`, `SESSION_SECRET`, `AGENT_MODE=gemini`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `FRONTEND_URL` (`https://support-ops-ai-agent-alchemist-digi.vercel.app`). | [supportops-ai-agentalchemistdigitalsolution-production.up.railway.app/health](https://supportops-ai-agentalchemistdigitalsolution-production.up.railway.app/health) |
| Frontend (Next.js) | Vercel | `frontend` | Application Preset: `Next.js`. Variable (Config): `NEXT_PUBLIC_API_URL` (`https://supportops-ai-agentalchemistdigitalsolution-production.up.railway.app`). | [support-ops-ai-agent-alchemist-digi.vercel.app](https://support-ops-ai-agent-alchemist-digi.vercel.app) |

Set credentials in each platform's environment settings (never commit `.env`). Because `NEXT_PUBLIC_API_URL` is embedded at build time, trigger a fresh Vercel deploy without build cache whenever the backend origin changes.

*(If deploying the backend to Vercel instead, [backend/vercel.json](backend/vercel.json) configures `index.py` for the FastAPI preset.)*

## Screenshots

![Landing page](docs/screenshots/landing.png)

![Customer chat and order sidebar](docs/screenshots/chat.png)

![Manager approval queue](docs/screenshots/approvals.png)

![Ticket trace with tool calls](docs/screenshots/trace.png)
