"""Multi-agent orchestration engine with deterministic constraint guardrails and trace persistence."""

from datetime import timedelta
import json
import sqlite3
import uuid
from typing import Any

from pydantic import ValidationError

from app.adapters.routing import compute_route, haversine_km
from app.adapters.weather import get_weather_snapshot
from app.config import settings
from app.db import parse_utc, utc_now_iso
from app.schemas import StructuredAgentOutput


def _is_fresh(iso_ts: str, max_hours: int) -> tuple[bool, float]:
    now = parse_utc(utc_now_iso())
    observed = parse_utc(iso_ts)
    age_hours = max(0.0, (now - observed).total_seconds() / 3600.0)
    return age_hours <= max_hours, round(age_hours, 2)


def _persist_agent_run(
    conn: sqlite3.Connection,
    incident_id: str,
    request_id: str,
    output: StructuredAgentOutput,
    input_ref: str,
    started_at: str,
    error_summary: str | None = None,
) -> dict[str, Any]:
    run_id = f"run_{uuid.uuid4().hex[:10]}"
    completed_at = utc_now_iso()
    conn.execute(
        """
        INSERT INTO agent_runs (
            id, incident_id, request_id, agent_name, input_reference,
            output_summary_json, status, started_at, completed_at, error_summary
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            incident_id,
            request_id,
            output.agent_name,
            input_ref,
            output.model_dump_json(),
            output.status,
            started_at,
            completed_at,
            error_summary,
        ),
    )
    return {
        "id": run_id,
        "agent_name": output.agent_name,
        "status": output.status,
        "started_at": started_at,
        "completed_at": completed_at,
        "error_summary": error_summary,
        "output": output.model_dump(),
    }


def _run_situation_agent(
    incident: dict[str, Any],
    closures: list[dict[str, Any]],
) -> tuple[StructuredAgentOutput, dict[str, Any]]:
    now = utc_now_iso()
    weather = get_weather_snapshot(
        float(incident["center_lat"]),
        float(incident["center_lng"]),
        incident["area_name"],
    )
    active_closures = [c for c in closures if c["status"] == "active"]
    warnings = list(weather.get("warnings", []))
    if active_closures:
        warnings.append(
            f"{len(active_closures)} active road disruption(s) reported in {incident['area_name']}."
        )

    status = "success"
    if weather["status"] in ("unavailable", "degraded"):
        status = "needs_review"

    output = StructuredAgentOutput(
        agent_name="Situation Agent",
        status=status,
        summary=(
            f"Incident '{incident['name']}' ({incident['incident_type']}) in {incident['area_name']}: "
            f"{weather['summary']} Active road disruptions: {len(active_closures)}."
        ),
        findings=[
            {
                "weather_status": weather["status"],
                "weather_source": weather["source"],
                "is_simulated": weather["is_simulated"],
                "active_closures_count": len(active_closures),
                "closed_roads": [c["road_name"] for c in active_closures if c["severity"] == "closed"],
            }
        ],
        recommendations=[
            {
                "action": "Monitor low-lying crossings and require driver confirmation on flood-prone routes."
            }
        ],
        warnings=warnings,
        source_references=[weather["source"], "road_conditions_table"],
        observed_at=weather["observed_at"],
        generated_at=now,
        confidence_or_uncertainty=(
            "Low confidence (weather feed unavailable)"
            if weather["status"] == "unavailable"
            else ("Moderate (SIMULATED weather fixture)" if weather["is_simulated"] else "High (live feed)")
        ),
    )
    return output, weather


def _run_supply_agent(
    request_row: dict[str, Any],
    inventory_rows: list[dict[str, Any]],
) -> tuple[StructuredAgentOutput, list[dict[str, Any]]]:
    now = utc_now_iso()
    requested_qty = float(request_row["quantity"])
    item_name = request_row["item_name"]
    unit = request_row["unit_of_measure"]

    candidates: list[dict[str, Any]] = []
    warnings: list[str] = []
    stale_count = 0

    for inv in inventory_rows:
        if inv["item_id"] != request_row["item_id"]:
            continue
        qty = float(inv["quantity_available"])
        if qty <= 0:
            continue
        is_fresh, age_hrs = _is_fresh(inv["last_confirmed_at"], settings.inventory_freshness_hours)
        if not is_fresh:
            stale_count += 1
        if inv["readiness_status"] == "unconfirmed":
            is_fresh = False
        dist_km = round(
            haversine_km(
                float(inv["lat"]),
                float(inv["lng"]),
                float(request_row["lat"]),
                float(request_row["lng"]),
            ),
            2,
        )
        candidates.append(
            {
                **inv,
                "is_fresh": is_fresh,
                "age_hours": age_hrs,
                "straight_line_km": dist_km,
            }
        )

    # Sort: fresh ready stock first, then sufficient qty, then closer supplier
    candidates.sort(
        key=lambda c: (
            0 if (c["is_fresh"] and c["readiness_status"] == "ready") else 1,
            0 if float(c["quantity_available"]) >= requested_qty else 1,
            c["straight_line_km"],
        )
    )

    total_fresh_qty = sum(
        float(c["quantity_available"])
        for c in candidates
        if c["is_fresh"] and c["readiness_status"] == "ready"
    )
    total_all_qty = sum(float(c["quantity_available"]) for c in candidates)

    if not candidates:
        status = "needs_review"
        warnings.append(f"No recorded inventory available for {item_name} ({unit}).")
    else:
        top = candidates[0]
        if not top["is_fresh"]:
            warnings.append(
                f"Top candidate at {top['supplier_name']} is STALE (confirmed {top['age_hours']}h ago; "
                f"threshold {settings.inventory_freshness_hours}h) or unconfirmed."
            )
        if float(top["quantity_available"]) < requested_qty:
            warnings.append(
                f"Insufficient single-source stock: requested {requested_qty:g} {unit}, "
                f"top candidate has {float(top['quantity_available']):g} {unit}."
            )
        if stale_count > 0 and total_fresh_qty < requested_qty:
            warnings.append(
                f"Confirmed fresh stock ({total_fresh_qty:g} {unit}) is below requested {requested_qty:g} {unit}."
            )
        status = "success" if (top["is_fresh"] and float(top["quantity_available"]) >= requested_qty) else "partial"

    summary = (
        f"Evaluated {len(candidates)} supplier record(s) for {requested_qty:g} {unit} of {item_name}. "
        f"Fresh ready stock: {total_fresh_qty:g} {unit}; total recorded: {total_all_qty:g} {unit}."
    )
    output = StructuredAgentOutput(
        agent_name="Supply Agent",
        status=status,
        summary=summary,
        findings=[
            {
                "inventory_record_id": c["id"],
                "supplier_name": c["supplier_name"],
                "quantity_available": c["quantity_available"],
                "unit": unit,
                "readiness_status": c["readiness_status"],
                "last_confirmed_at": c["last_confirmed_at"],
                "is_fresh": c["is_fresh"],
                "age_hours": c["age_hours"],
            }
            for c in candidates
        ],
        recommendations=(
            [
                {
                    "inventory_record_id": candidates[0]["id"],
                    "supplier_name": candidates[0]["supplier_name"],
                    "recommended_qty": min(requested_qty, float(candidates[0]["quantity_available"])),
                }
            ]
            if candidates
            else []
        ),
        warnings=warnings,
        source_references=["inventory_records_table", "suppliers_table"],
        observed_at=candidates[0]["last_confirmed_at"] if candidates else now,
        generated_at=now,
        confidence_or_uncertainty=(
            "High (fresh confirmed stock)"
            if status == "success"
            else "Needs verification (shortfall or stale stock)"
        ),
    )
    return output, candidates


def _run_routing_agent(
    request_row: dict[str, Any],
    selected_supplier: dict[str, Any] | None,
    closures: list[dict[str, Any]],
) -> tuple[StructuredAgentOutput, dict[str, Any]]:
    now = utc_now_iso()
    if selected_supplier is None:
        empty_route = {
            "status": "unavailable",
            "route_available": False,
            "route_reference": "NO_SUPPLIER_SELECTED",
            "route_source": "Routing Adapter",
            "distance_km": None,
            "eta_minutes": None,
            "geometry": [],
            "avoided_closures": [],
            "hazardous_segments": [],
            "retrieved_at": now,
            "warnings": ["Cannot compute route without a candidate supplier."],
        }
        output = StructuredAgentOutput(
            agent_name="Routing Agent",
            status="needs_review",
            summary="No candidate supplier available for route computation.",
            findings=[],
            recommendations=[],
            warnings=empty_route["warnings"],
            source_references=["road_conditions_table"],
            observed_at=now,
            generated_at=now,
            confidence_or_uncertainty="Unavailable",
        )
        return output, empty_route

    route = compute_route(
        float(selected_supplier["lat"]),
        float(selected_supplier["lng"]),
        float(request_row["lat"]),
        float(request_row["lng"]),
        closures,
    )
    if route["status"] == "degraded":
        status = "needs_review"
    elif route["status"] == "blocked":
        status = "needs_review"
    elif route["avoided_closures"] or route["hazardous_segments"]:
        status = "partial"
    else:
        status = "success"

    summary = (
        f"Route from {selected_supplier['supplier_name']} to {request_row['location_name']}: "
        + (
            f"{route['distance_km']} km, ~{route['eta_minutes']} min via {route['route_reference']}."
            if route["route_available"]
            else f"Unavailable ({route['route_reference']})."
        )
    )
    output = StructuredAgentOutput(
        agent_name="Routing Agent",
        status=status,
        summary=summary,
        findings=[
            {
                "route_available": route["route_available"],
                "distance_km": route["distance_km"],
                "eta_minutes": route["eta_minutes"],
                "avoided_closures": route["avoided_closures"],
                "hazardous_segments": route["hazardous_segments"],
            }
        ],
        recommendations=(
            [{"route_reference": route["route_reference"], "route_source": route["route_source"]}]
            if route["route_available"]
            else []
        ),
        warnings=route["warnings"],
        source_references=[route["route_source"], "road_conditions_table"],
        observed_at=route["retrieved_at"],
        generated_at=now,
        confidence_or_uncertainty=(
            "Low (routing unavailable or blocked)"
            if not route["route_available"]
            else "Advisory only — road safety is never guaranteed"
        ),
    )
    return output, route


def _run_allocation_agent(
    request_row: dict[str, Any],
    selected_supplier: dict[str, Any] | None,
    vehicles: list[dict[str, Any]],
    route: dict[str, Any],
) -> tuple[StructuredAgentOutput, dict[str, Any] | None, float, bool]:
    """Deterministic constraint enforcement + structured allocation proposal."""
    now = utc_now_iso()

    if settings.simulate_malformed_agent:
        # Simulate an LLM/agent returning malformed unstructured output -> caught by schema validator
        raw_malformed = {"unexpected_key": "corrupted payload without required fields"}
        try:
            StructuredAgentOutput.model_validate(raw_malformed)
        except ValidationError as exc:
            fallback = StructuredAgentOutput(
                agent_name="Allocation Agent",
                status="failed",
                summary="Allocation Agent output failed strict schema validation; escalated for manual review.",
                findings=[{"validation_error": str(exc.errors()[0]["msg"])}],
                recommendations=[],
                warnings=[
                    "Simulated malformed agent output detected and blocked by deterministic schema guard.",
                    "Coordinator must manually review stock and vehicle assignment.",
                ],
                source_references=["schema_validator"],
                observed_at=now,
                generated_at=now,
                confidence_or_uncertainty="Failed validation",
            )
            return fallback, None, 0.0, True

    requested_qty = float(request_row["quantity"])
    available_vehicles = []
    warnings: list[str] = []

    for v in vehicles:
        if v["status"] != "available":
            continue
        is_fresh, age_hrs = _is_fresh(v["location_updated_at"], settings.vehicle_freshness_hours)
        dist_to_supplier = (
            round(
                haversine_km(
                    float(v["lat"]),
                    float(v["lng"]),
                    float(selected_supplier["lat"]),
                    float(selected_supplier["lng"]),
                ),
                2,
            )
            if selected_supplier
            else 0.0
        )
        available_vehicles.append(
            {
                **v,
                "is_location_fresh": is_fresh,
                "location_age_hours": age_hrs,
                "dist_to_supplier_km": dist_to_supplier,
            }
        )

    available_vehicles.sort(
        key=lambda v: (
            0 if v["is_location_fresh"] else 1,
            0 if float(v["max_capacity_units"]) >= requested_qty else 1,
            v["dist_to_supplier_km"],
        )
    )

    chosen_vehicle = available_vehicles[0] if available_vehicles else None
    if chosen_vehicle is None:
        warnings.append("No vehicles currently have status 'available'.")
    elif not chosen_vehicle["is_location_fresh"]:
        warnings.append(
            f"Vehicle {chosen_vehicle['callsign']} location is STALE "
            f"(updated {chosen_vehicle['location_age_hours']}h ago; threshold {settings.vehicle_freshness_hours}h)."
        )

    if selected_supplier is None or chosen_vehicle is None:
        proposed_qty = 0.0
        is_partial = True
    else:
        # Hard deterministic caps: never exceed requested, available stock, or vehicle capacity
        proposed_qty = min(
            requested_qty,
            float(selected_supplier["quantity_available"]),
            float(chosen_vehicle["max_capacity_units"]),
        )
        is_partial = proposed_qty < requested_qty
        if float(chosen_vehicle["max_capacity_units"]) < requested_qty:
            warnings.append(
                f"Vehicle {chosen_vehicle['callsign']} capacity ({chosen_vehicle['max_capacity_units']:g}) "
                f"is below requested quantity ({requested_qty:g}); capped to capacity."
            )

    if not route.get("route_available"):
        warnings.append("Route is unavailable or blocked; human review mandatory before approval.")

    clean_ok = (
        selected_supplier is not None
        and chosen_vehicle is not None
        and chosen_vehicle["is_location_fresh"]
        and selected_supplier["is_fresh"]
        and not is_partial
        and route.get("route_available", False)
    )
    status = "success" if clean_ok else ("partial" if proposed_qty > 0 and route.get("route_available") else "needs_review")

    summary = (
        f"Proposed {proposed_qty:g} {request_row['unit_of_measure']} via "
        f"{chosen_vehicle['callsign'] if chosen_vehicle else 'UNASSIGNED'} from "
        f"{selected_supplier['supplier_name'] if selected_supplier else 'NO SUPPLIER'}."
    )
    output = StructuredAgentOutput(
        agent_name="Allocation Agent",
        status=status,
        summary=summary,
        findings=[
            {
                "requested_quantity": requested_qty,
                "proposed_quantity": proposed_qty,
                "is_partial": is_partial,
                "vehicle_id": chosen_vehicle["id"] if chosen_vehicle else None,
                "vehicle_callsign": chosen_vehicle["callsign"] if chosen_vehicle else None,
                "vehicle_capacity": chosen_vehicle["max_capacity_units"] if chosen_vehicle else None,
            }
        ],
        recommendations=(
            [
                {
                    "inventory_record_id": selected_supplier["id"],
                    "vehicle_id": chosen_vehicle["id"],
                    "proposed_quantity": proposed_qty,
                }
            ]
            if selected_supplier and chosen_vehicle and proposed_qty > 0
            else []
        ),
        warnings=warnings,
        source_references=["deterministic_constraint_engine", "vehicles_table"],
        observed_at=chosen_vehicle["location_updated_at"] if chosen_vehicle else now,
        generated_at=now,
        confidence_or_uncertainty=(
            "High (all constraints satisfied)"
            if clean_ok
            else "Requires human review due to constraints or warnings"
        ),
    )
    return output, chosen_vehicle, proposed_qty, is_partial


def run_proposal_swarm(
    conn: sqlite3.Connection,
    incident: dict[str, Any],
    request_row: dict[str, Any],
    inventory_rows: list[dict[str, Any]],
    vehicles: list[dict[str, Any]],
    closures: list[dict[str, Any]],
) -> dict[str, Any]:
    """Execute the 5-agent pipeline, enforce deterministic checks, and persist AgentRuns + Proposal."""
    started = utc_now_iso()

    sit_out, weather = _run_situation_agent(incident, closures)
    sup_out, candidates = _run_supply_agent(request_row, inventory_rows)
    selected_supplier = candidates[0] if candidates else None
    rte_out, route = _run_routing_agent(request_row, selected_supplier, closures)
    alloc_out, chosen_vehicle, proposed_qty, is_partial = _run_allocation_agent(
        request_row, selected_supplier, vehicles, route
    )

    specialist_outputs = [sit_out, sup_out, rte_out, alloc_out]
    all_warnings: list[str] = []
    for out in specialist_outputs:
        for w in out.warnings:
            if w not in all_warnings:
                all_warnings.append(w)

    has_critical_issue = (
        alloc_out.status in ("failed", "needs_review")
        or rte_out.status == "needs_review"
        or sup_out.status == "needs_review"
        or sit_out.status == "needs_review"
        or (selected_supplier is not None and not selected_supplier["is_fresh"])
        or (chosen_vehicle is not None and not chosen_vehicle["is_location_fresh"])
        or is_partial
        or not route.get("route_available", False)
    )

    proposal_status = "needs_review" if has_critical_issue else "pending_review"
    coord_status = "needs_review" if has_critical_issue else "success"

    rationale_parts = [
        f"Request for {float(request_row['quantity']):g} {request_row['unit_of_measure']} of {request_row['item_name']} ({request_row['urgency'].upper()}) at {request_row['location_name']}.",
        sup_out.summary,
        rte_out.summary,
        alloc_out.summary,
        "Human coordinator approval is required before dispatch.",
    ]
    rationale = " ".join(rationale_parts)

    coord_out = StructuredAgentOutput(
        agent_name="Coordinator Agent",
        status=coord_status,
        summary=(
            f"Consolidated proposal ({proposal_status}): {proposed_qty:g} {request_row['unit_of_measure']} "
            f"with {len(all_warnings)} warning(s). Awaiting human coordinator approval."
        ),
        findings=[
            {
                "specialist_statuses": {o.agent_name: o.status for o in specialist_outputs},
                "proposal_status": proposal_status,
                "warning_count": len(all_warnings),
            }
        ],
        recommendations=[
            {
                "human_action_required": "Approve, edit, or reject proposal before dispatch.",
                "proposed_quantity": proposed_qty,
                "is_partial": is_partial,
            }
        ],
        warnings=all_warnings,
        source_references=[o.agent_name for o in specialist_outputs],
        observed_at=utc_now_iso(),
        generated_at=utc_now_iso(),
        confidence_or_uncertainty=(
            "Needs coordinator review before dispatch" if has_critical_issue else "Ready for coordinator review"
        ),
    )

    # Persist all 5 AgentRun records
    runs = []
    for out in [*specialist_outputs, coord_out]:
        err = "; ".join(out.warnings) if out.status == "failed" else None
        runs.append(
            _persist_agent_run(
                conn=conn,
                incident_id=incident["id"],
                request_id=request_row["id"],
                output=out,
                input_ref=f"request:{request_row['id']}",
                started_at=started,
                error_summary=err,
            )
        )

    # Supersede any prior pending proposals for this request
    conn.execute(
        """
        UPDATE delivery_proposals
        SET status = 'superseded'
        WHERE request_id = ? AND status IN ('pending_review', 'needs_review')
        """,
        (request_row["id"],),
    )

    proposal_id = f"prop_{uuid.uuid4().hex[:10]}"
    now = utc_now_iso()
    agent_summary = {
        "weather": weather,
        "agent_runs": runs,
    }
    conn.execute(
        """
        INSERT INTO delivery_proposals (
            id, request_id, inventory_record_id, vehicle_id, route_reference,
            route_geometry_json, route_distance_km, route_eta_minutes, route_source,
            proposed_quantity, is_partial, status, rationale, warnings_json,
            agent_summary_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            proposal_id,
            request_row["id"],
            selected_supplier["id"] if (selected_supplier and alloc_out.status != "failed") else None,
            chosen_vehicle["id"] if (chosen_vehicle and alloc_out.status != "failed") else None,
            route["route_reference"],
            json.dumps(route["geometry"]),
            route["distance_km"],
            route["eta_minutes"],
            route["route_source"],
            proposed_qty,
            1 if is_partial else 0,
            proposal_status,
            rationale,
            json.dumps(all_warnings),
            json.dumps(agent_summary),
            now,
        ),
    )

    if request_row["status"] == "open":
        conn.execute(
            "UPDATE supply_requests SET status = 'proposed', updated_at = ? WHERE id = ?",
            (now, request_row["id"]),
        )

    return {
        "proposal_id": proposal_id,
        "status": proposal_status,
        "proposed_quantity": proposed_qty,
        "is_partial": is_partial,
        "warnings": all_warnings,
        "runs": runs,
    }

