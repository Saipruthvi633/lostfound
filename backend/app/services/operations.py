"""Operations service: incidents, requests, inventory, vehicles, road closures, and metrics."""

import json
import sqlite3
import uuid
from typing import Any

from app.adapters.routing import DEMO_NODES, DEMO_SEGMENTS
from app.adapters.weather import get_weather_snapshot
from app.audit import record_audit
from app.config import settings
from app.db import parse_utc, utc_now_iso
from app.schemas import (
    IncidentCreate,
    IncidentUpdate,
    InventoryPatch,
    InventoryUpsert,
    RoadConditionCreate,
    RoadConditionUpdate,
    SupplyRequestCreate,
    VehicleCreate,
    VehicleUpdate,
)
from app.security import Actor, AppError, require_roles


def _is_fresh(iso_ts: str, max_hours: int) -> tuple[bool, float]:
    now = parse_utc(utc_now_iso())
    observed = parse_utc(iso_ts)
    age_hours = max(0.0, (now - observed).total_seconds() / 3600.0)
    return age_hours <= max_hours, round(age_hours, 2)


def list_incidents(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM incidents ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]


def get_incident_or_404(conn: sqlite3.Connection, incident_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
    if not row:
        raise AppError(404, "INCIDENT_NOT_FOUND", f"Incident '{incident_id}' not found.")
    return dict(row)


def create_incident(conn: sqlite3.Connection, actor: Actor, payload: IncidentCreate) -> dict[str, Any]:
    require_roles(actor, {"coordinator", "admin"}, "create_incident")
    inc_id = f"inc_{uuid.uuid4().hex[:8]}"
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO incidents (id, name, incident_type, area_name, center_lat, center_lng, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, 'active', ?, ?)
        """,
        (inc_id, payload.name, payload.incident_type, payload.area_name, payload.center_lat, payload.center_lng, now, now),
    )
    created = get_incident_or_404(conn, inc_id)
    record_audit(conn, actor, "incident_created", "incident", inc_id, after=created)
    return created


def update_incident(
    conn: sqlite3.Connection, actor: Actor, incident_id: str, payload: IncidentUpdate
) -> dict[str, Any]:
    require_roles(actor, {"coordinator", "admin"}, "update_incident")
    before = get_incident_or_404(conn, incident_id)
    now = utc_now_iso()
    conn.execute(
        """
        UPDATE incidents
        SET name = COALESCE(?, name),
            area_name = COALESCE(?, area_name),
            status = COALESCE(?, status),
            updated_at = ?
        WHERE id = ?
        """,
        (payload.name, payload.area_name, payload.status, now, incident_id),
    )
    after = get_incident_or_404(conn, incident_id)
    record_audit(conn, actor, "incident_updated", "incident", incident_id, before=before, after=after)
    return after


def list_items(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute("SELECT * FROM items ORDER BY name").fetchall()]


def list_suppliers(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute("SELECT * FROM suppliers ORDER BY name").fetchall()]


def list_inventory(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT ir.*, s.name AS supplier_name, s.organization_id AS supplier_org_id,
               s.location_name, s.lat, s.lng, i.name AS item_name, i.unit_of_measure, i.category
        FROM inventory_records ir
        JOIN suppliers s ON s.id = ir.supplier_id
        JOIN items i ON i.id = ir.item_id
        ORDER BY i.name, s.name
        """
    ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        is_fresh, age_hrs = _is_fresh(d["last_confirmed_at"], settings.inventory_freshness_hours)
        d["is_fresh"] = is_fresh and d["readiness_status"] != "unconfirmed"
        d["age_hours"] = age_hrs
        result.append(d)
    return result


def upsert_inventory(conn: sqlite3.Connection, actor: Actor, payload: InventoryUpsert) -> dict[str, Any]:
    require_roles(actor, {"supplier", "coordinator", "admin"}, "upsert_inventory")
    sup = conn.execute("SELECT * FROM suppliers WHERE id = ?", (payload.supplier_id,)).fetchone()
    if not sup:
        raise AppError(404, "SUPPLIER_NOT_FOUND", f"Supplier '{payload.supplier_id}' not found.")
    if actor.role == "supplier" and sup["organization_id"] != actor.organization_id:
        raise AppError(403, "FORBIDDEN_ORG_SCOPE", "Suppliers can only manage their own organization's inventory.")
    item = conn.execute("SELECT * FROM items WHERE id = ?", (payload.item_id,)).fetchone()
    if not item:
        raise AppError(404, "ITEM_NOT_FOUND", f"Item '{payload.item_id}' not found.")

    now = utc_now_iso()
    confirmed_at = now if payload.confirm_now else (payload.last_confirmed_at or now)
    existing = conn.execute(
        "SELECT * FROM inventory_records WHERE supplier_id = ? AND item_id = ?",
        (payload.supplier_id, payload.item_id),
    ).fetchone()

    if existing:
        before = dict(existing)
        conn.execute(
            """
            UPDATE inventory_records
            SET quantity_available = ?, readiness_status = ?, last_confirmed_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (payload.quantity_available, payload.readiness_status, confirmed_at, now, existing["id"]),
        )
        inv_id = existing["id"]
        action = "inventory_updated"
    else:
        before = None
        inv_id = f"inv_{uuid.uuid4().hex[:8]}"
        conn.execute(
            """
            INSERT INTO inventory_records (
                id, supplier_id, item_id, quantity_available, readiness_status, last_confirmed_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (inv_id, payload.supplier_id, payload.item_id, payload.quantity_available, payload.readiness_status, confirmed_at, now),
        )
        action = "inventory_created"

    after = [r for r in list_inventory(conn) if r["id"] == inv_id][0]
    record_audit(conn, actor, action, "inventory_record", inv_id, before=before, after=after)
    return after


def patch_inventory(
    conn: sqlite3.Connection, actor: Actor, inventory_id: str, payload: InventoryPatch
) -> dict[str, Any]:
    require_roles(actor, {"supplier", "coordinator", "admin"}, "patch_inventory")
    row = conn.execute(
        """
        SELECT ir.*, s.organization_id AS supplier_org_id
        FROM inventory_records ir
        JOIN suppliers s ON s.id = ir.supplier_id
        WHERE ir.id = ?
        """,
        (inventory_id,),
    ).fetchone()
    if not row:
        raise AppError(404, "INVENTORY_NOT_FOUND", f"Inventory record '{inventory_id}' not found.")
    if actor.role == "supplier" and row["supplier_org_id"] != actor.organization_id:
        raise AppError(403, "FORBIDDEN_ORG_SCOPE", "Cannot edit another organization's inventory.")

    before = dict(row)
    now = utc_now_iso()
    new_qty = payload.quantity_available if payload.quantity_available is not None else row["quantity_available"]
    new_status = payload.readiness_status if payload.readiness_status is not None else row["readiness_status"]
    new_confirmed = now if payload.confirm_now else (payload.last_confirmed_at or row["last_confirmed_at"])

    conn.execute(
        """
        UPDATE inventory_records
        SET quantity_available = ?, readiness_status = ?, last_confirmed_at = ?, updated_at = ?
        WHERE id = ?
        """,
        (new_qty, new_status, new_confirmed, now, inventory_id),
    )
    after = [r for r in list_inventory(conn) if r["id"] == inventory_id][0]
    record_audit(conn, actor, "inventory_updated", "inventory_record", inventory_id, before=before, after=after)
    return after


def list_vehicles(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM vehicles ORDER BY callsign").fetchall()
    result = []
    for r in rows:
        d = dict(r)
        is_fresh, age_hrs = _is_fresh(d["location_updated_at"], settings.vehicle_freshness_hours)
        d["is_location_fresh"] = is_fresh
        d["location_age_hours"] = age_hrs
        result.append(d)
    return result


def create_vehicle(conn: sqlite3.Connection, actor: Actor, payload: VehicleCreate) -> dict[str, Any]:
    require_roles(actor, {"fleet", "coordinator", "admin"}, "create_vehicle")
    veh_id = f"veh_{uuid.uuid4().hex[:8]}"
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO vehicles (
            id, organization_id, callsign, vehicle_type, max_capacity_units, suitability_notes,
            status, location_name, lat, lng, location_source, location_updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'MANUAL', ?)
        """,
        (
            veh_id,
            actor.organization_id,
            payload.callsign,
            payload.vehicle_type,
            payload.max_capacity_units,
            payload.suitability_notes,
            payload.status,
            payload.location_name,
            payload.lat,
            payload.lng,
            now,
        ),
    )
    after = [v for v in list_vehicles(conn) if v["id"] == veh_id][0]
    record_audit(conn, actor, "vehicle_created", "vehicle", veh_id, after=after)
    return after


def update_vehicle(
    conn: sqlite3.Connection, actor: Actor, vehicle_id: str, payload: VehicleUpdate
) -> dict[str, Any]:
    require_roles(actor, {"fleet", "coordinator", "admin"}, "update_vehicle")
    row = conn.execute("SELECT * FROM vehicles WHERE id = ?", (vehicle_id,)).fetchone()
    if not row:
        raise AppError(404, "VEHICLE_NOT_FOUND", f"Vehicle '{vehicle_id}' not found.")
    before = dict(row)
    now = utc_now_iso()
    loc_updated = payload.location_updated_at or (
        now if (payload.lat is not None or payload.lng is not None or payload.location_name is not None) else row["location_updated_at"]
    )
    conn.execute(
        """
        UPDATE vehicles
        SET status = COALESCE(?, status),
            location_name = COALESCE(?, location_name),
            lat = COALESCE(?, lat),
            lng = COALESCE(?, lng),
            location_source = COALESCE(?, location_source),
            location_updated_at = ?
        WHERE id = ?
        """,
        (
            payload.status,
            payload.location_name,
            payload.lat,
            payload.lng,
            payload.location_source,
            loc_updated,
            vehicle_id,
        ),
    )
    after = [v for v in list_vehicles(conn) if v["id"] == vehicle_id][0]
    record_audit(conn, actor, "vehicle_updated", "vehicle", vehicle_id, before=before, after=after)
    return after


def list_requests(conn: sqlite3.Connection, incident_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT sr.*, i.name AS item_name, i.unit_of_measure, i.category,
               u.display_name AS requester_name, o.name AS organization_name
        FROM supply_requests sr
        JOIN items i ON i.id = sr.item_id
        JOIN users u ON u.id = sr.requester_id
        JOIN organizations o ON o.id = sr.organization_id
        WHERE sr.incident_id = ?
        ORDER BY
            CASE sr.urgency
                WHEN 'critical' THEN 1
                WHEN 'high' THEN 2
                WHEN 'medium' THEN 3
                ELSE 4
            END,
            sr.created_at ASC
        """,
        (incident_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def create_supply_request(
    conn: sqlite3.Connection, actor: Actor, incident_id: str, payload: SupplyRequestCreate
) -> dict[str, Any]:
    require_roles(actor, {"coordinator", "requester", "admin"}, "create_supply_request")
    get_incident_or_404(conn, incident_id)
    item = conn.execute("SELECT * FROM items WHERE id = ?", (payload.item_id,)).fetchone()
    if not item:
        raise AppError(404, "ITEM_NOT_FOUND", f"Item '{payload.item_id}' not found.")

    req_id = f"req_{uuid.uuid4().hex[:8]}"
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO supply_requests (
            id, incident_id, requester_id, organization_id, item_id, quantity, urgency,
            location_name, lat, lng, notes, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)
        """,
        (
            req_id,
            incident_id,
            actor.id,
            actor.organization_id,
            payload.item_id,
            payload.quantity,
            payload.urgency,
            payload.location_name,
            payload.lat,
            payload.lng,
            payload.notes,
            now,
            now,
        ),
    )
    created = [r for r in list_requests(conn, incident_id) if r["id"] == req_id][0]
    record_audit(conn, actor, "supply_request_created", "supply_request", req_id, after=created)
    return created


def list_road_conditions(conn: sqlite3.Connection, incident_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM road_conditions WHERE incident_id = ? ORDER BY observed_at DESC",
        (incident_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def create_road_condition(
    conn: sqlite3.Connection, actor: Actor, incident_id: str, payload: RoadConditionCreate
) -> dict[str, Any]:
    require_roles(actor, {"coordinator", "fleet", "admin"}, "create_road_condition")
    get_incident_or_404(conn, incident_id)

    rc_id = f"rc_{uuid.uuid4().hex[:8]}"
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO road_conditions (
            id, incident_id, segment_id, road_name, condition_type, severity,
            reason, source, status, start_lat, start_lng, end_lat, end_lng, observed_at, expires_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?, ?)
        """,
        (
            rc_id,
            incident_id,
            payload.segment_id,
            payload.road_name,
            payload.condition_type,
            payload.severity,
            payload.reason,
            payload.source,
            payload.start_lat,
            payload.start_lng,
            payload.end_lat,
            payload.end_lng,
            now,
            payload.expires_at,
        ),
    )

    # Flag any active proposals referencing this road segment or road name for re-evaluation
    impacted_proposals = conn.execute(
        """
        SELECT dp.id, dp.route_reference, dp.warnings_json, dp.status
        FROM delivery_proposals dp
        JOIN supply_requests sr ON sr.id = dp.request_id
        WHERE sr.incident_id = ? AND dp.status IN ('pending_review', 'needs_review')
        """,
        (incident_id,),
    ).fetchall()

    seg_name_match = next((s.name for s in DEMO_SEGMENTS if s.id == payload.segment_id), payload.road_name)
    for prop in impacted_proposals:
        if payload.road_name in prop["route_reference"] or seg_name_match in prop["route_reference"]:
            warnings = json.loads(prop["warnings_json"])
            msg = f"Impacted by new {payload.severity} road condition on {payload.road_name}: {payload.reason}. Re-run proposal recommended."
            if msg not in warnings:
                warnings.append(msg)
            conn.execute(
                "UPDATE delivery_proposals SET status = 'needs_review', warnings_json = ? WHERE id = ?",
                (json.dumps(warnings), prop["id"]),
            )

    created = dict(conn.execute("SELECT * FROM road_conditions WHERE id = ?", (rc_id,)).fetchone())
    record_audit(conn, actor, "road_condition_created", "road_condition", rc_id, after=created)
    return created


def update_road_condition(
    conn: sqlite3.Connection, actor: Actor, rc_id: str, payload: RoadConditionUpdate
) -> dict[str, Any]:
    require_roles(actor, {"coordinator", "fleet", "admin"}, "update_road_condition")
    row = conn.execute("SELECT * FROM road_conditions WHERE id = ?", (rc_id,)).fetchone()
    if not row:
        raise AppError(404, "ROAD_CONDITION_NOT_FOUND", f"Road condition '{rc_id}' not found.")
    before = dict(row)
    conn.execute("UPDATE road_conditions SET status = ? WHERE id = ?", (payload.status, rc_id))
    after = dict(conn.execute("SELECT * FROM road_conditions WHERE id = ?", (rc_id,)).fetchone())
    record_audit(conn, actor, "road_condition_updated", "road_condition", rc_id, before=before, after=after)
    return after


def get_road_graph_metadata() -> dict[str, Any]:
    """Expose road graph nodes & segments so the UI can render closures & selectable segments."""
    return {
        "nodes": [
            {"id": n.id, "name": n.name, "lat": n.lat, "lng": n.lng}
            for n in DEMO_NODES.values()
        ],
        "segments": [
            {
                "id": s.id,
                "name": s.name,
                "from_node": s.from_node,
                "to_node": s.to_node,
                "start_lat": DEMO_NODES[s.from_node].lat,
                "start_lng": DEMO_NODES[s.from_node].lng,
                "end_lat": DEMO_NODES[s.to_node].lat,
                "end_lng": DEMO_NODES[s.to_node].lng,
                "distance_km": s.distance_km,
            }
            for s in DEMO_SEGMENTS
        ],
    }


def compute_operational_metrics(conn: sqlite3.Connection, incident_id: str) -> dict[str, Any]:
    """Compute live workflow metrics defined in PRD Section 10."""
    requests = list_requests(conn, incident_id)
    inventory = list_inventory(conn)
    vehicles = list_vehicles(conn)
    closures = [c for c in list_road_conditions(conn, incident_id) if c["status"] == "active"]

    assignments = conn.execute(
        """
        SELECT da.*
        FROM delivery_assignments da
        JOIN supply_requests sr ON sr.id = da.request_id
        WHERE sr.incident_id = ?
        """,
        (incident_id,),
    ).fetchall()

    total_req_qty = sum(float(r["quantity"]) for r in requests)
    approved_qty = sum(float(a["approved_quantity"]) for a in assignments if a["status"] != "cancelled")
    fulfilment_pct = round((approved_qty / total_req_qty) * 100.0, 1) if total_req_qty > 0 else 0.0

    active_assignments = [a for a in assignments if a["status"] != "cancelled"]
    completed_assignments = [a for a in active_assignments if a["status"] in ("completed", "partial_completed")]
    completion_pct = (
        round((len(completed_assignments) / len(active_assignments)) * 100.0, 1)
        if active_assignments
        else 0.0
    )

    fresh_inv = [i for i in inventory if i["is_fresh"]]
    freshness_pct = round((len(fresh_inv) / len(inventory)) * 100.0, 1) if inventory else 0.0

    stale_inv_count = len([i for i in inventory if not i["is_fresh"]])
    stale_veh_count = len([v for v in vehicles if not v["is_location_fresh"]])
    unassigned_urgent = len(
        [r for r in requests if r["urgency"] in ("critical", "high") and r["status"] in ("open", "proposed")]
    )
    delayed_or_blocked = len([a for a in assignments if a["status"] in ("delayed", "blocked")])

    audit_count = conn.execute("SELECT COUNT(*) AS c FROM audit_events").fetchone()["c"]
    agent_runs_count = conn.execute(
        "SELECT COUNT(*) AS c FROM agent_runs WHERE incident_id = ?", (incident_id,)
    ).fetchone()["c"]

    return {
        "total_requests": len(requests),
        "unassigned_urgent_requests": unassigned_urgent,
        "fulfilment_coverage_pct": fulfilment_pct,
        "assignment_completion_rate_pct": completion_pct,
        "inventory_freshness_pct": freshness_pct,
        "stale_inventory_count": stale_inv_count,
        "stale_vehicle_count": stale_veh_count,
        "active_road_closures_count": len(closures),
        "delayed_or_blocked_deliveries": delayed_or_blocked,
        "total_exceptions": stale_inv_count + stale_veh_count + len(closures) + unassigned_urgent + delayed_or_blocked,
        "audit_events_count": audit_count,
        "agent_runs_count": agent_runs_count,
    }


def get_incident_overview(conn: sqlite3.Connection, incident_id: str) -> dict[str, Any]:
    incident = get_incident_or_404(conn, incident_id)
    weather = get_weather_snapshot(
        float(incident["center_lat"]), float(incident["center_lng"]), incident["area_name"]
    )
    return {
        "incident": incident,
        "weather": weather,
        "requests": list_requests(conn, incident_id),
        "inventory": list_inventory(conn),
        "suppliers": list_suppliers(conn),
        "vehicles": list_vehicles(conn),
        "road_conditions": list_road_conditions(conn, incident_id),
        "road_graph": get_road_graph_metadata(),
        "metrics": compute_operational_metrics(conn, incident_id),
        "simulation_flags": {
            "simulate_weather_outage": settings.simulate_weather_outage,
            "simulate_routing_outage": settings.simulate_routing_outage,
            "simulate_malformed_agent": settings.simulate_malformed_agent,
            "use_live_weather": settings.use_live_weather,
        },
    }

