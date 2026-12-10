# ReliefGrid Architecture & Engineering Overview

## System Architecture (Modular Monolith)

```text
React + TypeScript SPA (frontend/)
   │  REST over HTTPS/JSON (X-User-Id, Idempotency-Key)
   ▼
FastAPI API Gateway (backend/app/main.py)
   ├── Security & RBAC (backend/app/security.py)
   ├── Audit & Idempotency (backend/app/audit.py)
   ├── Operations Service (backend/app/services/operations.py)
   ├── Proposals & Delivery Service (backend/app/services/proposals.py)
   ├── Multi-Agent Orchestrator (backend/app/agents/orchestrator.py)
   │     ├── Situation Agent
   │     ├── Supply Agent
   │     ├── Routing Agent
   │     ├── Allocation Agent (deterministic constraint guardrails)
   │     └── Coordinator Agent (conflict synthesis + needs_review gating)
   └── External Adapters
         ├── Weather Adapter (backend/app/adapters/weather.py)
         └── Routing Adapter (backend/app/adapters/routing.py)
   │
   ▼
SQLite Relational Store (backend/app/migrations/001_init.sql)
```

## Core Design Principles

1. **Human-in-the-Loop Dispatch:** Agents generate proposals (`pending_review` or `needs_review`); only an authenticated `coordinator` or `admin` can approve/edit/reject dispatch via `POST /api/v1/proposals/{id}/decision`.
2. **Deterministic Guardrails:** Stock limits, unit matching, vehicle capacity, staleness windows, and delivery state transitions are enforced in Python application code and SQL constraints—never solely by LLM output.
3. **Graceful Degradation:** Weather/routing outages and malformed agent outputs transition proposals safely to `needs_review` with explicit warnings; the UI also provides an offline **Tactical Grid** map fallback.
4. **Auditability & Idempotency:** All critical mutations write to `audit_events`; proposal generation, decisions, and delivery events honor `Idempotency-Key`.

