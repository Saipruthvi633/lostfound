"""FastAPI application entry point for ReliefGrid MVP."""

from contextlib import asynccontextmanager
from pathlib import Path
import uuid
from typing import Any

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.audit import check_idempotency, record_audit, save_idempotency
from app.config import settings
from app.db import db_session
from app.schemas import (
    DeliveryEventCreate,
    IncidentCreate,
    IncidentUpdate,
    InventoryPatch,
    InventoryUpsert,
    ProposalDecision,
    RoadConditionCreate,
    RoadConditionUpdate,
    SimulationFlagsUpdate,
    SupplyRequestCreate,
    VehicleCreate,
    VehicleUpdate,
)
from app.security import Actor, AppError, get_current_actor, require_roles
from app.seed import initialize_and_seed
from app.services import operations, proposals


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_and_seed(force_reset=False)
    yield


app = FastAPI(
    title="ReliefGrid MVP API",
    version="1.0.0",
    description="Human-supervised multi-agent emergency response & supply chain coordination API.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.code,
            "message": exc.message,
            "details": exc.details,
            "trace_id": f"trc_{uuid.uuid4().hex[:10]}",
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        {
            "field": ".".join(str(p) for p in err.get("loc", [])),
            "issue": err.get("msg", "Invalid value"),
        }
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "code": "VALIDATION_ERROR",
            "message": "Request validation failed.",
            "details": details,
            "trace_id": f"trc_{uuid.uuid4().hex[:10]}",
        },
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={
            "code": "INTERNAL_ERROR",
            "message": f"Unexpected server error: {type(exc).__name__}",
            "details": [],
            "trace_id": f"trc_{uuid.uuid4().hex[:10]}",
        },
    )


@app.get("/api/v1/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "mode": "hackathon-mvp-simulated"}


@app.get("/api/v1/auth/personas")
def list_demo_personas() -> list[dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.display_name, u.role, u.organization_id, o.name AS organization_name
            FROM users u
            JOIN organizations o ON o.id = u.organization_id
            WHERE u.status = 'active'
            ORDER BY CASE u.role
                WHEN 'coordinator' THEN 1
                WHEN 'supplier' THEN 2
                WHEN 'fleet' THEN 3
                WHEN 'requester' THEN 4
                ELSE 5
            END
            """
        ).fetchall()
        return [dict(r) for r in rows]


@app.get("/api/v1/auth/me")
def get_me(actor: Actor = Depends(get_current_actor)) -> dict[str, Any]:
    return {
        "id": actor.id,
        "display_name": actor.display_name,
        "role": actor.role,
        "organization_id": actor.organization_id,
    }


@app.get("/api/v1/incidents")
def get_incidents(_: Actor = Depends(get_current_actor)) -> list[dict[str, Any]]:
    with db_session() as conn:
        return operations.list_incidents(conn)


@app.post("/api/v1/incidents", status_code=201)
def create_incident(
    payload: IncidentCreate, actor: Actor = Depends(get_current_actor)
) -> dict[str, Any]:
    with db_session() as conn:
        return operations.create_incident(conn, actor, payload)


@app.patch("/api/v1/incidents/{incident_id}")
def update_incident(
    incident_id: str, payload: IncidentUpdate, actor: Actor = Depends(get_current_actor)
) -> dict[str, Any]:
    with db_session() as conn:
        return operations.update_incident(conn, actor, incident_id, payload)


@app.get("/api/v1/incidents/{incident_id}/overview")
def get_overview(
    incident_id: str, _: Actor = Depends(get_current_actor)
) -> dict[str, Any]:
    with db_session() as conn:
        overview = operations.get_incident_overview(conn, incident_id)
        overview["proposals"] = proposals.list_proposals(conn, incident_id)
        overview["assignments"] = proposals.list_assignments(conn, incident_id)
        overview["agent_runs"] = proposals.list_agent_runs(conn, incident_id)
        return overview


@app.get("/api/v1/items")
def get_items(_: Actor = Depends(get_current_actor)) -> list[dict[str, Any]]:
    with db_session() as conn:
        return operations.list_items(conn)


@app.get("/api/v1/suppliers")
def get_suppliers(_: Actor = Depends(get_current_actor)) -> list[dict[str, Any]]:
    with db_session() as conn:
        return operations.list_suppliers(conn)


@app.get("/api/v1/incidents/{incident_id}/requests")
def get_requests(
    incident_id: str, _: Actor = Depends(get_current_actor)
) -> list[dict[str, Any]]:
    with db_session() as conn:
        operations.get_incident_or_404(conn, incident_id)
        return operations.list_requests(conn, incident_id)


@app.post("/api/v1/incidents/{incident_id}/requests", status_code=201)
def create_request(
    incident_id: str,
    payload: SupplyRequestCreate,
    actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    with db_session() as conn:
        return operations.create_supply_request(conn, actor, incident_id, payload)


@app.get("/api/v1/inventory")
def get_inventory(_: Actor = Depends(get_current_actor)) -> list[dict[str, Any]]:
    with db_session() as conn:
        return operations.list_inventory(conn)


@app.put("/api/v1/inventory")
def upsert_inventory(
    payload: InventoryUpsert, actor: Actor = Depends(get_current_actor)
) -> dict[str, Any]:
    with db_session() as conn:
        return operations.upsert_inventory(conn, actor, payload)


@app.patch("/api/v1/inventory/{inventory_id}")
def patch_inventory(
    inventory_id: str,
    payload: InventoryPatch,
    actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    with db_session() as conn:
        return operations.patch_inventory(conn, actor, inventory_id, payload)


@app.get("/api/v1/vehicles")
def get_vehicles(_: Actor = Depends(get_current_actor)) -> list[dict[str, Any]]:
    with db_session() as conn:
        return operations.list_vehicles(conn)


@app.post("/api/v1/vehicles", status_code=201)
def create_vehicle(
    payload: VehicleCreate, actor: Actor = Depends(get_current_actor)
) -> dict[str, Any]:
    with db_session() as conn:
        return operations.create_vehicle(conn, actor, payload)


@app.patch("/api/v1/vehicles/{vehicle_id}")
def update_vehicle(
    vehicle_id: str,
    payload: VehicleUpdate,
    actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    with db_session() as conn:
        return operations.update_vehicle(conn, actor, vehicle_id, payload)


@app.get("/api/v1/incidents/{incident_id}/closures")
def get_closures(
    incident_id: str, _: Actor = Depends(get_current_actor)
) -> list[dict[str, Any]]:
    with db_session() as conn:
        operations.get_incident_or_404(conn, incident_id)
        return operations.list_road_conditions(conn, incident_id)


@app.post("/api/v1/incidents/{incident_id}/closures", status_code=201)
def create_closure(
    incident_id: str,
    payload: RoadConditionCreate,
    actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    with db_session() as conn:
        return operations.create_road_condition(conn, actor, incident_id, payload)


@app.patch("/api/v1/closures/{rc_id}")
def update_closure(
    rc_id: str,
    payload: RoadConditionUpdate,
    actor: Actor = Depends(get_current_actor),
) -> dict[str, Any]:
    with db_session() as conn:
        return operations.update_road_condition(conn, actor, rc_id, payload)


@app.get("/api/v1/incidents/{incident_id}/proposals")
def get_proposals(
    incident_id: str, _: Actor = Depends(get_current_actor)
) -> list[dict[str, Any]]:
    with db_session() as conn:
        operations.get_incident_or_404(conn, incident_id)
        return proposals.list_proposals(conn, incident_id)


@app.post("/api/v1/requests/{request_id}/proposals", status_code=201)
def create_proposal(
    request_id: str,
    actor: Actor = Depends(get_current_actor),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> JSONResponse:
    endpoint = f"POST:/api/v1/requests/{request_id}/proposals"
    with db_session() as conn:
        cached = check_idempotency(conn, idempotency_key, endpoint, actor.id)
        if cached:
            return JSONResponse(status_code=cached[0], content=cached[1])
        result = proposals.generate_proposal_for_request(conn, actor, request_id)
        save_idempotency(conn, idempotency_key, endpoint, actor.id, 201, result)
        return JSONResponse(status_code=201, content=result)


@app.post("/api/v1/proposals/{proposal_id}/decision")
def decide_proposal(
    proposal_id: str,
    payload: ProposalDecision,
    actor: Actor = Depends(get_current_actor),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> JSONResponse:
    endpoint = f"POST:/api/v1/proposals/{proposal_id}/decision"
    with db_session() as conn:
        cached = check_idempotency(conn, idempotency_key, endpoint, actor.id)
        if cached:
            return JSONResponse(status_code=cached[0], content=cached[1])
        result = proposals.decide_proposal(conn, actor, proposal_id, payload)
        save_idempotency(conn, idempotency_key, endpoint, actor.id, 200, result)
        return JSONResponse(status_code=200, content=result)


@app.get("/api/v1/incidents/{incident_id}/assignments")
def get_assignments(
    incident_id: str, _: Actor = Depends(get_current_actor)
) -> list[dict[str, Any]]:
    with db_session() as conn:
        operations.get_incident_or_404(conn, incident_id)
        return proposals.list_assignments(conn, incident_id)


@app.post("/api/v1/assignments/{assignment_id}/events", status_code=201)
def add_delivery_event(
    assignment_id: str,
    payload: DeliveryEventCreate,
    actor: Actor = Depends(get_current_actor),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> JSONResponse:
    endpoint = f"POST:/api/v1/assignments/{assignment_id}/events"
    with db_session() as conn:
        cached = check_idempotency(conn, idempotency_key, endpoint, actor.id)
        if cached:
            return JSONResponse(status_code=cached[0], content=cached[1])
        result = proposals.add_delivery_event(conn, actor, assignment_id, payload)
        save_idempotency(conn, idempotency_key, endpoint, actor.id, 201, result)
        return JSONResponse(status_code=201, content=result)


@app.get("/api/v1/incidents/{incident_id}/agent-runs")
def get_agent_runs(
    incident_id: str, _: Actor = Depends(get_current_actor)
) -> list[dict[str, Any]]:
    with db_session() as conn:
        operations.get_incident_or_404(conn, incident_id)
        return proposals.list_agent_runs(conn, incident_id)


@app.get("/api/v1/audit")
def get_audit(
    limit: int = Query(default=100, ge=1, le=250),
    actor: Actor = Depends(get_current_actor),
) -> list[dict[str, Any]]:
    require_roles(actor, {"coordinator", "admin", "supplier", "fleet", "requester"}, "read_audit")
    with db_session() as conn:
        return proposals.list_audit_events(conn, limit=limit)


@app.post("/api/v1/admin/simulation-flags")
def update_simulation_flags(
    payload: SimulationFlagsUpdate,
    actor: Actor = Depends(get_current_actor),
) -> dict[str, bool]:
    require_roles(actor, {"coordinator", "admin"}, "update_simulation_flags")
    if payload.simulate_weather_outage is not None:
        settings.simulate_weather_outage = payload.simulate_weather_outage
    if payload.simulate_routing_outage is not None:
        settings.simulate_routing_outage = payload.simulate_routing_outage
    if payload.simulate_malformed_agent is not None:
        settings.simulate_malformed_agent = payload.simulate_malformed_agent
    if payload.use_live_weather is not None:
        settings.use_live_weather = payload.use_live_weather
    with db_session() as conn:
        record_audit(
            conn,
            actor,
            "simulation_flags_updated",
            "system",
            "simulation_flags",
            after={
                "simulate_weather_outage": settings.simulate_weather_outage,
                "simulate_routing_outage": settings.simulate_routing_outage,
                "simulate_malformed_agent": settings.simulate_malformed_agent,
                "use_live_weather": settings.use_live_weather,
            },
        )
    return {
        "simulate_weather_outage": settings.simulate_weather_outage,
        "simulate_routing_outage": settings.simulate_routing_outage,
        "simulate_malformed_agent": settings.simulate_malformed_agent,
        "use_live_weather": settings.use_live_weather,
    }


@app.post("/api/v1/admin/reset-demo")
def reset_demo(actor: Actor = Depends(get_current_actor)) -> dict[str, str]:
    require_roles(actor, {"coordinator", "admin"}, "reset_demo")
    settings.simulate_weather_outage = False
    settings.simulate_routing_outage = False
    settings.simulate_malformed_agent = False
    settings.use_live_weather = False
    initialize_and_seed(force_reset=True)
    return {"status": "reset_complete", "incident_id": "inc_flood_01"}


# Serve built frontend assets when available
FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="static")

