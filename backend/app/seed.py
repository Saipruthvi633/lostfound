"""Deterministic synthetic flood demo scenario and reset helper."""

from datetime import datetime, timedelta, timezone
import sqlite3

from app.config import settings
from app.db import db_session, run_migrations, utc_now_iso


def _iso_hours_ago(hours: float) -> str:
    dt = datetime.now(timezone.utc) - timedelta(hours=hours)
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def seed_database(conn: sqlite3.Connection, force_reset: bool = False) -> None:
    """Populate synthetic Riverbend Monsoon Flood 2026 scenario."""
    if not force_reset:
        existing = conn.execute("SELECT COUNT(*) AS cnt FROM incidents").fetchone()
        if existing and existing["cnt"] > 0:
            return

    # Clear tables in reverse dependency order on reset
    for table in [
        "idempotency_keys",
        "audit_events",
        "agent_runs",
        "delivery_events",
        "delivery_assignments",
        "delivery_proposals",
        "road_conditions",
        "supply_requests",
        "vehicles",
        "inventory_records",
        "suppliers",
        "items",
        "incidents",
        "users",
        "organizations",
    ]:
        conn.execute(f"DELETE FROM {table}")

    now = utc_now_iso()
    stale_14h = _iso_hours_ago(14)
    stale_9h = _iso_hours_ago(9)
    fresh_1h = _iso_hours_ago(1)
    fresh_30m = _iso_hours_ago(0.5)

    # Organizations
    orgs = [
        ("org_cmd", "Riverbend Emergency Command (SIMULATED)", "command", "ops@riverbend-demo.org", now),
        ("org_sup_1", "Northridge & Eastside Supply Network (SIMULATED)", "supplier", "supply@riverbend-demo.org", now),
        ("org_fleet", "Delta Relief Fleet Unit (SIMULATED)", "fleet", "fleet@riverbend-demo.org", now),
        ("org_ngo", "Community Aid Volunteers (SIMULATED)", "ngo", "ngo@riverbend-demo.org", now),
    ]
    conn.executemany(
        "INSERT INTO organizations (id, name, type, contact_info, created_at) VALUES (?, ?, ?, ?, ?)",
        orgs,
    )

    # Users (Personas)
    users = [
        ("usr_coord", "Maya Rao (Operations Coordinator)", "coordinator", "org_cmd", "active", now),
        ("usr_supplier", "Arjun Mehta (Warehouse Manager)", "supplier", "org_sup_1", "active", now),
        ("usr_fleet", "Kiran Das (Fleet Lead / Driver)", "fleet", "org_fleet", "active", now),
        ("usr_ngo", "Elena Cruz (NGO Field Requester)", "requester", "org_ngo", "active", now),
        ("usr_admin", "Sam Patel (System Administrator)", "admin", "org_cmd", "active", now),
    ]
    conn.executemany(
        "INSERT INTO users (id, display_name, role, organization_id, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        users,
    )

    # Incident
    conn.execute(
        """
        INSERT INTO incidents (id, name, incident_type, area_name, center_lat, center_lng, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "inc_flood_01",
            "Riverbend Monsoon Flood 2026 [SIMULATED]",
            "Flood",
            "Riverbend Valley & South Delta (Synthetic Area)",
            16.5062,
            80.6480,
            "active",
            _iso_hours_ago(4),
            now,
        ),
    )

    # Items
    items = [
        ("itm_water", "Clean Drinking Water", "Water & Hydration", "litres"),
        ("itm_med", "Emergency Trauma & First-Aid Kits", "Medical", "kits"),
        ("itm_food", "Ready-to-Eat Ration Packs", "Food", "boxes"),
        ("itm_tarp", "Waterproof Shelter Tarps", "Shelter", "units"),
    ]
    conn.executemany(
        "INSERT INTO items (id, name, category, unit_of_measure) VALUES (?, ?, ?, ?)",
        items,
    )

    # Suppliers
    suppliers = [
        ("sup_west", "org_sup_1", "Westgate Logistics Hub (SIMULATED)", "Westgate Industrial Park", 16.5180, 80.6050, "+000-555-0101", "active"),
        ("sup_north", "org_sup_1", "Northridge Medical Depot (SIMULATED)", "Northridge Sector 4", 16.5350, 80.6420, "+000-555-0102", "active"),
        ("sup_east", "org_sup_1", "Eastside Relief Warehouse (SIMULATED)", "Eastside Freight Yard", 16.5100, 80.6880, "+000-555-0103", "active"),
    ]
    conn.executemany(
        """
        INSERT INTO suppliers (id, organization_id, name, location_name, lat, lng, contact_phone, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        suppliers,
    )

    # Inventory (mix of fresh ready stock, limited stock, and intentionally STALE stock)
    inventory = [
        ("inv_01", "sup_east", "itm_water", 2500.0, "ready", fresh_1h, fresh_1h),
        ("inv_02", "sup_west", "itm_water", 900.0, "ready", stale_14h, stale_14h),
        ("inv_03", "sup_north", "itm_med", 60.0, "ready", fresh_30m, fresh_30m),
        ("inv_04", "sup_east", "itm_food", 120.0, "ready", fresh_1h, fresh_1h),
        ("inv_05", "sup_west", "itm_tarp", 45.0, "unconfirmed", stale_14h, stale_14h),
    ]
    conn.executemany(
        """
        INSERT INTO inventory_records (
            id, supplier_id, item_id, quantity_available, readiness_status, last_confirmed_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        inventory,
    )

    # Vehicles
    vehicles = [
        ("veh_01", "org_fleet", "TRUCK-ALPHA", "4x4 Heavy Relief Truck", 3000.0, "High-clearance flood capable", "available", "Central Command Staging", 16.5062, 80.6480, "SIMULATED", fresh_30m),
        ("veh_02", "org_fleet", "VAN-BRAVO", "Rapid Medical Van", 120.0, "Cold-chain & medical kits", "available", "Northridge Staging", 16.5330, 80.6440, "SIMULATED", fresh_1h),
        ("veh_03", "org_fleet", "TRUCK-CHARLIE", "Medium Cargo Carrier", 800.0, "Standard flatbed", "available", "Westgate Yard", 16.5190, 80.6070, "SIMULATED (STALE)", stale_9h),
    ]
    conn.executemany(
        """
        INSERT INTO vehicles (
            id, organization_id, callsign, vehicle_type, max_capacity_units, suitability_notes,
            status, location_name, lat, lng, location_source, location_updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        vehicles,
    )

    # Supply Requests
    requests = [
        ("req_01", "inc_flood_01", "usr_ngo", "org_ngo", "itm_water", 1500.0, "critical", "South Delta Flood Shelter", 16.4720, 80.6580, "220 displaced residents; potable water depleted.", "open", _iso_hours_ago(2), now),
        ("req_02", "inc_flood_01", "usr_ngo", "org_ngo", "itm_med", 40.0, "high", "Kaveri Ward Clinic", 16.4890, 80.6820, "Triage clinic low on sterile trauma packs.", "open", _iso_hours_ago(1.5), now),
        ("req_03", "inc_flood_01", "usr_coord", "org_cmd", "itm_food", 200.0, "medium", "Lowlands Ferry Crossing", 16.4860, 80.6350, "Exceeds single warehouse stock (120 boxes) to demonstrate shortage detection.", "open", _iso_hours_ago(1), now),
    ]
    conn.executemany(
        """
        INSERT INTO supply_requests (
            id, incident_id, requester_id, organization_id, item_id, quantity, urgency,
            location_name, lat, lng, notes, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        requests,
    )

    # Initial Road Closure
    conn.execute(
        """
        INSERT INTO road_conditions (
            id, incident_id, segment_id, road_name, condition_type, severity,
            reason, source, status, start_lat, start_lng, end_lat, end_lng, observed_at, expires_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "rc_01",
            "inc_flood_01",
            "seg_central_south",
            "Market Floodway Road",
            "flooded",
            "closed",
            "Water depth 1.2m across low-lying culvert (SIMULATED)",
            "Field Scout Report (SIMULATED)",
            "active",
            16.5062,
            80.6480,
            16.4860,
            80.6350,
            fresh_1h,
            None,
        ),
    )

    # Initial audit marker
    conn.execute(
        """
        INSERT INTO audit_events (id, actor_id, actor_role, action, entity_type, entity_id, before_json, after_json, occurred_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "aud_seed_01",
            "usr_admin",
            "admin",
            "demo_scenario_seeded",
            "incident",
            "inc_flood_01",
            None,
            '{"scenario": "Riverbend Monsoon Flood 2026 [SIMULATED]"}',
            now,
        ),
    )


def initialize_and_seed(force_reset: bool = False) -> None:
    """Run migrations and ensure demo scenario is initialized."""
    run_migrations(settings.db_path)
    with db_session(settings.db_path) as conn:
        seed_database(conn, force_reset=force_reset)

