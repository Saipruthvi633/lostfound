-- ReliefGrid MVP Relational Schema (001_init.sql)
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS organizations (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('command', 'supplier', 'fleet', 'ngo')),
    contact_info TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('coordinator', 'supplier', 'fleet', 'requester', 'admin')),
    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    incident_type TEXT NOT NULL,
    area_name TEXT NOT NULL,
    center_lat REAL NOT NULL,
    center_lng REAL NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'monitoring', 'closed')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    unit_of_measure TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS suppliers (
    id TEXT PRIMARY KEY,
    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    location_name TEXT NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    contact_phone TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'inactive'))
);

CREATE TABLE IF NOT EXISTS inventory_records (
    id TEXT PRIMARY KEY,
    supplier_id TEXT NOT NULL REFERENCES suppliers(id) ON DELETE RESTRICT,
    item_id TEXT NOT NULL REFERENCES items(id) ON DELETE RESTRICT,
    quantity_available REAL NOT NULL CHECK (quantity_available >= 0),
    readiness_status TEXT NOT NULL CHECK (readiness_status IN ('ready', 'reserved', 'unconfirmed')),
    last_confirmed_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (supplier_id, item_id)
);

CREATE TABLE IF NOT EXISTS vehicles (
    id TEXT PRIMARY KEY,
    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    callsign TEXT NOT NULL,
    vehicle_type TEXT NOT NULL,
    max_capacity_units REAL NOT NULL CHECK (max_capacity_units > 0),
    suitability_notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('available', 'assigned', 'in_transit', 'unavailable')),
    location_name TEXT NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    location_source TEXT NOT NULL DEFAULT 'SIMULATED',
    location_updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS supply_requests (
    id TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE RESTRICT,
    requester_id TEXT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    item_id TEXT NOT NULL REFERENCES items(id) ON DELETE RESTRICT,
    quantity REAL NOT NULL CHECK (quantity > 0),
    urgency TEXT NOT NULL CHECK (urgency IN ('critical', 'high', 'medium', 'low')),
    location_name TEXT NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('open', 'proposed', 'approved', 'in_transit', 'completed', 'partial', 'blocked', 'cancelled')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS road_conditions (
    id TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE RESTRICT,
    segment_id TEXT NOT NULL,
    road_name TEXT NOT NULL,
    condition_type TEXT NOT NULL CHECK (condition_type IN ('flooded', 'bridge_damaged', 'landslide', 'debris', 'restricted')),
    severity TEXT NOT NULL CHECK (severity IN ('closed', 'hazardous')),
    reason TEXT NOT NULL,
    source TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'cleared', 'expired')),
    start_lat REAL NOT NULL,
    start_lng REAL NOT NULL,
    end_lat REAL NOT NULL,
    end_lng REAL NOT NULL,
    observed_at TEXT NOT NULL,
    expires_at TEXT
);

CREATE TABLE IF NOT EXISTS delivery_proposals (
    id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL REFERENCES supply_requests(id) ON DELETE RESTRICT,
    inventory_record_id TEXT REFERENCES inventory_records(id) ON DELETE RESTRICT,
    vehicle_id TEXT REFERENCES vehicles(id) ON DELETE RESTRICT,
    route_reference TEXT NOT NULL,
    route_geometry_json TEXT NOT NULL,
    route_distance_km REAL,
    route_eta_minutes REAL,
    route_source TEXT NOT NULL,
    proposed_quantity REAL NOT NULL CHECK (proposed_quantity >= 0),
    is_partial INTEGER NOT NULL DEFAULT 0 CHECK (is_partial IN (0, 1)),
    status TEXT NOT NULL CHECK (status IN ('pending_review', 'needs_review', 'approved', 'rejected', 'superseded')),
    rationale TEXT NOT NULL,
    warnings_json TEXT NOT NULL,
    agent_summary_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    reviewed_by TEXT REFERENCES users(id) ON DELETE RESTRICT,
    reviewed_at TEXT,
    review_note TEXT
);

CREATE TABLE IF NOT EXISTS delivery_assignments (
    id TEXT PRIMARY KEY,
    proposal_id TEXT NOT NULL UNIQUE REFERENCES delivery_proposals(id) ON DELETE RESTRICT,
    request_id TEXT NOT NULL REFERENCES supply_requests(id) ON DELETE RESTRICT,
    inventory_record_id TEXT NOT NULL REFERENCES inventory_records(id) ON DELETE RESTRICT,
    vehicle_id TEXT NOT NULL REFERENCES vehicles(id) ON DELETE RESTRICT,
    approved_quantity REAL NOT NULL CHECK (approved_quantity > 0),
    approved_by TEXT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    approved_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('assigned', 'en_route', 'delayed', 'blocked', 'completed', 'partial_completed', 'cancelled')),
    assigned_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS delivery_events (
    id TEXT PRIMARY KEY,
    assignment_id TEXT NOT NULL REFERENCES delivery_assignments(id) ON DELETE RESTRICT,
    status TEXT NOT NULL CHECK (status IN ('assigned', 'en_route', 'delayed', 'blocked', 'completed', 'partial_completed', 'cancelled')),
    lat REAL,
    lng REAL,
    note TEXT NOT NULL DEFAULT '',
    actor_id TEXT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    occurred_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE RESTRICT,
    request_id TEXT REFERENCES supply_requests(id) ON DELETE RESTRICT,
    agent_name TEXT NOT NULL,
    input_reference TEXT NOT NULL,
    output_summary_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('success', 'partial', 'needs_review', 'failed')),
    started_at TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    error_summary TEXT
);

CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    before_json TEXT,
    after_json TEXT,
    occurred_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS idempotency_keys (
    idempotency_key TEXT PRIMARY KEY,
    endpoint TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_requests_incident_status_urgency
    ON supply_requests(incident_id, status, urgency);
CREATE INDEX IF NOT EXISTS idx_inventory_item_confirmed
    ON inventory_records(item_id, last_confirmed_at);
CREATE INDEX IF NOT EXISTS idx_closures_incident_status
    ON road_conditions(incident_id, status);
CREATE INDEX IF NOT EXISTS idx_proposals_request_status
    ON delivery_proposals(request_id, status);
CREATE INDEX IF NOT EXISTS idx_audit_entity_time
    ON audit_events(entity_type, entity_id, occurred_at DESC);
