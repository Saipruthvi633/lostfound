"""Proposal generation, human coordinator approval, and delivery assignment lifecycle."""

import json
import sqlite3
import uuid
from typing import Any

from app.agents.orchestrator import run_proposal_swarm
from app.audit import record_audit
from app.db import utc_now_iso
from app.schemas import DeliveryEventCreate, ProposalDecision
from app.security import Actor, AppError, require_roles
from app.services.operations import (
    get_incident_or_404,
    list_inventory,
    list_road_conditions,
    list_vehicles,
)


ALLOWED_ASSIGNMENT_TRANSITIONS: dict[str, set[str]] = {
    "assigned": {"en_route", "delayed", "blocked", "cancelled"},
    "en_route": {"delayed", "blocked", "completed", "partial_completed", "cancelled"},
    "delayed": {"en_route", "blocked", "completed", "partial_completed", "cancelled"},
    "blocked": {"en_route", "delayed", "cancelled"},
    "completed": set(),
    "partial_completed": set(),
    "cancelled": set(),
}


def _hydrate_proposal(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["route_geometry"] = json.loads(d.pop("route_geometry_json"))
    d["warnings"] = json.loads(d.pop("warnings_json"))
    d["agent_summary"] = json.loads(d.pop("agent_summary_json"))
    d["is_partial"] = bool(d["is_partial"])
    return d


def list_proposals(conn: sqlite3.Connection, incident_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT dp.*, sr.location_name AS request_location, sr.urgency, sr.quantity AS requested_quantity,
               i.name AS item_name, i.unit_of_measure,
               s.name AS supplier_name, v.callsign AS vehicle_callsign
        FROM delivery_proposals dp
        JOIN supply_requests sr ON sr.id = dp.request_id
        JOIN items i ON i.id = sr.item_id
        LEFT JOIN inventory_records ir ON ir.id = dp.inventory_record_id
        LEFT JOIN suppliers s ON s.id = ir.supplier_id
        LEFT JOIN vehicles v ON v.id = dp.vehicle_id
        WHERE sr.incident_id = ?
        ORDER BY dp.created_at DESC
        """,
        (incident_id,),
    ).fetchall()
    return [_hydrate_proposal(r) for r in rows]


def get_proposal_or_404(conn: sqlite3.Connection, proposal_id: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT dp.*, sr.incident_id, sr.location_name AS request_location, sr.urgency,
               sr.quantity AS requested_quantity, sr.item_id,
               i.name AS item_name, i.unit_of_measure,
               s.name AS supplier_name, v.callsign AS vehicle_callsign
        FROM delivery_proposals dp
        JOIN supply_requests sr ON sr.id = dp.request_id
        JOIN items i ON i.id = sr.item_id
        LEFT JOIN inventory_records ir ON ir.id = dp.inventory_record_id
        LEFT JOIN suppliers s ON s.id = ir.supplier_id
        LEFT JOIN vehicles v ON v.id = dp.vehicle_id
        WHERE dp.id = ?
        """,
        (proposal_id,),
    ).fetchone()
    if not row:
        raise AppError(404, "PROPOSAL_NOT_FOUND", f"Proposal '{proposal_id}' not found.")
    return _hydrate_proposal(row)


def generate_proposal_for_request(
    conn: sqlite3.Connection, actor: Actor, request_id: str
) -> dict[str, Any]:
    require_roles(actor, {"coordinator", "admin"}, "generate_proposal")
    req_row = conn.execute(
        """
        SELECT sr.*, i.name AS item_name, i.unit_of_measure
        FROM supply_requests sr
        JOIN items i ON i.id = sr.item_id
        WHERE sr.id = ?
        """,
        (request_id,),
    ).fetchone()
    if not req_row:
        raise AppError(404, "REQUEST_NOT_FOUND", f"Supply request '{request_id}' not found.")

    request_dict = dict(req_row)
    if request_dict["status"] in ("completed", "cancelled"):
        raise AppError(
            409,
            "REQUEST_CLOSED",
            f"Cannot generate proposal for request in status '{request_dict['status']}'.",
        )

    incident = get_incident_or_404(conn, request_dict["incident_id"])
    inventory = list_inventory(conn)
    vehicles = list_vehicles(conn)
    closures = list_road_conditions(conn, incident["id"])

    result = run_proposal_swarm(
        conn=conn,
        incident=incident,
        request_row=request_dict,
        inventory_rows=inventory,
        vehicles=vehicles,
        closures=closures,
    )
    proposal = get_proposal_or_404(conn, result["proposal_id"])
    record_audit(
        conn,
        actor,
        "proposal_generated",
        "delivery_proposal",
        proposal["id"],
        after={
            "request_id": request_id,
            "status": proposal["status"],
            "proposed_quantity": proposal["proposed_quantity"],
            "warnings": proposal["warnings"],
        },
    )
    return proposal


def decide_proposal(
    conn: sqlite3.Connection, actor: Actor, proposal_id: str, payload: ProposalDecision
) -> dict[str, Any]:
    """Enforce mandatory human coordinator approval/edit/rejection before dispatch."""
    require_roles(actor, {"coordinator", "admin"}, "decide_proposal")
    proposal = get_proposal_or_404(conn, proposal_id)

    if proposal["status"] in ("approved", "rejected", "superseded"):
        raise AppError(
            409,
            "PROPOSAL_ALREADY_DECIDED",
            f"Proposal '{proposal_id}' is already in terminal status '{proposal['status']}'.",
        )

    now = utc_now_iso()

    if payload.decision == "reject":
        conn.execute(
            """
            UPDATE delivery_proposals
            SET status = 'rejected', reviewed_by = ?, reviewed_at = ?, review_note = ?
            WHERE id = ?
            """,
            (actor.id, now, payload.note or "Rejected by coordinator", proposal_id),
        )
        updated = get_proposal_or_404(conn, proposal_id)
        record_audit(
            conn,
            actor,
            "proposal_rejected",
            "delivery_proposal",
            proposal_id,
            before={"status": proposal["status"]},
            after={"status": "rejected", "note": payload.note},
        )
        return {"proposal": updated, "assignment": None}

    inv_id = payload.edited_inventory_record_id or proposal["inventory_record_id"]
    veh_id = payload.edited_vehicle_id or proposal["vehicle_id"]
    qty = float(payload.edited_quantity if payload.edited_quantity is not None else proposal["proposed_quantity"])

    if not inv_id or not veh_id or qty <= 0:
        raise AppError(
            422,
            "INCOMPLETE_PROPOSAL_EDIT",
            "Approval requires valid inventory record, vehicle, and positive quantity.",
        )

    inv = conn.execute("SELECT * FROM inventory_records WHERE id = ?", (inv_id,)).fetchone()
    if not inv:
        raise AppError(404, "INVENTORY_NOT_FOUND", f"Inventory '{inv_id}' not found.")
    if inv["item_id"] != proposal["item_id"]:
        raise AppError(422, "ITEM_MISMATCH", "Selected inventory item does not match request item.")
    if qty > float(inv["quantity_available"]):
        raise AppError(
            422,
            "INSUFFICIENT_STOCK",
            f"Approved quantity ({qty:g}) exceeds available stock ({float(inv['quantity_available']):g}).",
        )

    veh = conn.execute("SELECT * FROM vehicles WHERE id = ?", (veh_id,)).fetchone()
    if not veh:
        raise AppError(404, "VEHICLE_NOT_FOUND", f"Vehicle '{veh_id}' not found.")
    if veh["status"] not in ("available",):
        raise AppError(409, "VEHICLE_UNAVAILABLE", f"Vehicle '{veh['callsign']}' is '{veh['status']}'.")
    if qty > float(veh["max_capacity_units"]):
        raise AppError(
            422,
            "CAPACITY_EXCEEDED",
            f"Approved quantity ({qty:g}) exceeds vehicle capacity ({float(veh['max_capacity_units']):g}).",
        )

    new_stock = float(inv["quantity_available"]) - qty
    conn.execute(
        "UPDATE inventory_records SET quantity_available = ?, updated_at = ? WHERE id = ?",
        (new_stock, now, inv_id),
    )
    conn.execute(
        "UPDATE vehicles SET status = 'assigned' WHERE id = ?",
        (veh_id,),
    )

    is_partial = 1 if qty < float(proposal["requested_quantity"]) else 0
    conn.execute(
        """
        UPDATE delivery_proposals
        SET inventory_record_id = ?, vehicle_id = ?, proposed_quantity = ?, is_partial = ?,
            status = 'approved', reviewed_by = ?, reviewed_at = ?, review_note = ?
        WHERE id = ?
        """,
        (
            inv_id,
            veh_id,
            qty,
            is_partial,
            actor.id,
            now,
            payload.note or ("Edited & approved by coordinator" if payload.decision == "edit_approve" else "Approved by coordinator"),
            proposal_id,
        ),
    )

    assign_id = f"asg_{uuid.uuid4().hex[:10]}"
    conn.execute(
        """
        INSERT INTO delivery_assignments (
            id, proposal_id, request_id, inventory_record_id, vehicle_id,
            approved_quantity, approved_by, approved_at, status, assigned_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'assigned', ?, ?)
        """,
        (assign_id, proposal_id, proposal["request_id"], inv_id, veh_id, qty, actor.id, now, now, now),
    )

    evt_id = f"evt_{uuid.uuid4().hex[:10]}"
    conn.execute(
        """
        INSERT INTO delivery_events (id, assignment_id, status, lat, lng, note, actor_id, occurred_at)
        VALUES (?, ?, 'assigned', ?, ?, ?, ?, ?)
        """,
        (
            evt_id,
            assign_id,
            veh["lat"],
            veh["lng"],
            f"Dispatch approved ({qty:g} {proposal['unit_of_measure']}). {payload.note}".strip(),
            actor.id,
            now,
        ),
    )

    conn.execute(
        "UPDATE supply_requests SET status = 'approved', updated_at = ? WHERE id = ?",
        (now, proposal["request_id"]),
    )

    updated_proposal = get_proposal_or_404(conn, proposal_id)
    assignment = get_assignment_or_404(conn, assign_id)
    record_audit(
        conn,
        actor,
        "proposal_edited_and_approved" if payload.decision == "edit_approve" else "proposal_approved",
        "delivery_assignment",
        assign_id,
        before={"proposal_status": proposal["status"], "stock": inv["quantity_available"]},
        after={"assignment_id": assign_id, "approved_quantity": qty, "vehicle_id": veh_id, "remaining_stock": new_stock},
    )
    return {"proposal": updated_proposal, "assignment": assignment}


def get_assignment_or_404(conn: sqlite3.Connection, assignment_id: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT da.*, sr.incident_id, sr.location_name AS destination_name, sr.lat AS dest_lat, sr.lng AS dest_lng,
               sr.urgency, sr.quantity AS requested_quantity,
               i.name AS item_name, i.unit_of_measure,
               s.name AS supplier_name, s.lat AS origin_lat, s.lng AS origin_lng,
               v.callsign AS vehicle_callsign, v.vehicle_type,
               dp.route_reference, dp.route_geometry_json, dp.route_distance_km, dp.route_eta_minutes,
               u.display_name AS approved_by_name
        FROM delivery_assignments da
        JOIN supply_requests sr ON sr.id = da.request_id
        JOIN items i ON i.id = sr.item_id
        JOIN inventory_records ir ON ir.id = da.inventory_record_id
        JOIN suppliers s ON s.id = ir.supplier_id
        JOIN vehicles v ON v.id = da.vehicle_id
        JOIN delivery_proposals dp ON dp.id = da.proposal_id
        JOIN users u ON u.id = da.approved_by
        WHERE da.id = ?
        """,
        (assignment_id,),
    ).fetchone()
    if not row:
        raise AppError(404, "ASSIGNMENT_NOT_FOUND", f"Delivery assignment '{assignment_id}' not found.")
    d = dict(row)
    d["route_geometry"] = json.loads(d.pop("route_geometry_json"))
    events = conn.execute(
        """
        SELECT de.*, u.display_name AS actor_name, u.role AS actor_role
        FROM delivery_events de
        JOIN users u ON u.id = de.actor_id
        WHERE de.assignment_id = ?
        ORDER BY de.occurred_at DESC
        """,
        (assignment_id,),
    ).fetchall()
    d["events"] = [dict(e) for e in events]
    return d


def list_assignments(conn: sqlite3.Connection, incident_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT da.id
        FROM delivery_assignments da
        JOIN supply_requests sr ON sr.id = da.request_id
        WHERE sr.incident_id = ?
        ORDER BY da.assigned_at DESC
        """,
        (incident_id,),
    ).fetchall()
    return [get_assignment_or_404(conn, r["id"]) for r in rows]


def add_delivery_event(
    conn: sqlite3.Connection, actor: Actor, assignment_id: str, payload: DeliveryEventCreate
) -> dict[str, Any]:
    require_roles(actor, {"fleet", "coordinator", "admin"}, "update_delivery_status")
    current = get_assignment_or_404(conn, assignment_id)
    cur_status = current["status"]
    allowed = ALLOWED_ASSIGNMENT_TRANSITIONS.get(cur_status, set())

    if payload.status not in allowed:
        raise AppError(
            409,
            "INVALID_DELIVERY_TRANSITION",
            f"Cannot transition delivery from '{cur_status}' to '{payload.status}'.",
        )

    now = utc_now_iso()
    evt_id = f"evt_{uuid.uuid4().hex[:10]}"
    conn.execute(
        """
        INSERT INTO delivery_events (id, assignment_id, status, lat, lng, note, actor_id, occurred_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (evt_id, assignment_id, payload.status, payload.lat, payload.lng, payload.note, actor.id, now),
    )
    conn.execute(
        "UPDATE delivery_assignments SET status = ?, updated_at = ? WHERE id = ?",
        (payload.status, now, assignment_id),
    )

    if payload.status == "en_route":
        conn.execute("UPDATE vehicles SET status = 'in_transit' WHERE id = ?", (current["vehicle_id"],))
        conn.execute("UPDATE supply_requests SET status = 'in_transit', updated_at = ? WHERE id = ?", (now, current["request_id"]))
    elif payload.status == "blocked":
        conn.execute("UPDATE supply_requests SET status = 'blocked', updated_at = ? WHERE id = ?", (now, current["request_id"]))
    elif payload.status in ("completed", "partial_completed"):
        conn.execute("UPDATE vehicles SET status = 'available' WHERE id = ?", (current["vehicle_id"],))
        req_status = "completed" if payload.status == "completed" else "partial"
        conn.execute("UPDATE supply_requests SET status = ?, updated_at = ? WHERE id = ?", (req_status, now, current["request_id"]))
    elif payload.status == "cancelled":
        conn.execute("UPDATE vehicles SET status = 'available' WHERE id = ?", (current["vehicle_id"],))
        conn.execute("UPDATE supply_requests SET status = 'open', updated_at = ? WHERE id = ?", (now, current["request_id"]))

    if payload.lat is not None and payload.lng is not None:
        conn.execute(
            "UPDATE vehicles SET lat = ?, lng = ?, location_source = 'FLEET_UPDATE', location_updated_at = ? WHERE id = ?",
            (payload.lat, payload.lng, now, current["vehicle_id"]),
        )

    updated = get_assignment_or_404(conn, assignment_id)
    record_audit(
        conn,
        actor,
        "delivery_status_updated",
        "delivery_assignment",
        assignment_id,
        before={"status": cur_status},
        after={"status": payload.status, "note": payload.note},
    )
    return updated


def list_agent_runs(conn: sqlite3.Connection, incident_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM agent_runs WHERE incident_id = ? ORDER BY started_at DESC, id DESC LIMIT 100",
        (incident_id,),
    ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["output_summary"] = json.loads(d.pop("output_summary_json"))
        result.append(d)
    return result


def list_audit_events(conn: sqlite3.Connection, limit: int = 100) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT ae.*, u.display_name AS actor_name
        FROM audit_events ae
        LEFT JOIN users u ON u.id = ae.actor_id
        ORDER BY ae.occurred_at DESC, ae.rowid DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["before"] = json.loads(d.pop("before_json")) if d["before_json"] else None
        d["after"] = json.loads(d.pop("after_json")) if d["after_json"] else None
        result.append(d)
    return result

