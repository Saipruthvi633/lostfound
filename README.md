# ReliefGrid — Autonomous Emergency Response & Supply Chain Logistics Swarm

Human-supervised AI decision-support platform consolidating emergency supply requests, regional supplier inventory, vehicle status, weather conditions, and road closures into explainable delivery proposals.

> **Safety & Demo Disclosure:** All pre-seeded scenario data (`Riverbend Monsoon Flood 2026 [SIMULATED]`) is synthetic. Route recommendations are advisory only and never guarantee physical road safety. A human coordinator must approve proposals before dispatch.

## Repository Structure

```text
.
├── .github/workflows/ci.yml   # CI pipeline (backend tests + frontend build)
├── .gitignore                 # Excludes local DBs, node_modules, dist, caches
├── README.md                  # Quick start and project overview
├── docs/
│   └── ARCHITECTURE.md        # System architecture, agents, and guardrails
├── backend/
│   ├── requirements.txt       # Python dependencies
│   ├── app/
│   │   ├── main.py            # FastAPI entry point & /api/v1 routes
│   │   ├── config.py          # Runtime settings & simulation flags
│   │   ├── db.py              # SQLite connections & migration runner
│   │   ├── migrations/        # Forward-only SQL schema migrations
│   │   ├── schemas.py         # Pydantic request/response/agent contracts
│   │   ├── security.py        # Server-side RBAC & error envelope
│   │   ├── audit.py           # Immutable audit events & idempotency
│   │   ├── seed.py            # Synthetic flood demo scenario & reset
│   │   ├── adapters/          # Weather & closure-aware road-graph routing
│   │   ├── agents/            # 5-agent swarm orchestrator
│   │   └── services/          # Operations, proposals, and delivery services
│   └── tests/
│       └── test_reliefgrid.py # Unit, RBAC, idempotency, and 9 E2E tests
└── frontend/
    ├── package.json           # React, TypeScript, Vite, Leaflet, Lucide
    ├── index.html
    └── src/
        ├── App.tsx            # Command dashboard & role switcher
        ├── api.ts             # Typed API client
        ├── types.ts           # TypeScript domain interfaces
        ├── styles.css         # Operational dark-slate theme
        └── components/
            ├── OperationalMap.tsx   # Leaflet OSM + offline SVG Tactical Grid
            ├── SwarmTracePanel.tsx  # 5-agent trace & warning inspector
            └── ActionModals.tsx     # Incident, request, closure, stock, vehicle modals
```

## Quick Start

### 1. Install Dependencies
```bash
pip install -r backend/requirements.txt
cd frontend && npm install && npm run build && cd ..
```

### 2. Run Verification Tests
```bash
python3 backend/tests/test_reliefgrid.py
```

### 3. Run Full-Stack Server (Backend + Built Frontend)
```bash
cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` in your browser.

### 4. Development Mode (Hot Reload)
- Terminal 1: `cd backend && uvicorn app.main:app --reload --port 8000`
- Terminal 2: `cd frontend && npm run dev` (proxied to port 8000)
