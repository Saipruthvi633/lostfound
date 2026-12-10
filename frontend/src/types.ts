export type UserRole = 'coordinator' | 'supplier' | 'fleet' | 'requester' | 'admin';

export interface Persona {
  id: string;
  display_name: string;
  role: UserRole;
  organization_id: string;
  organization_name: string;
}

export interface Incident {
  id: string;
  name: string;
  incident_type: string;
  area_name: string;
  center_lat: number;
  center_lng: number;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface WeatherSnapshot {
  status: 'ok' | 'degraded' | 'unavailable';
  is_simulated: boolean;
  location: string;
  condition: string;
  temperature_c: number | null;
  precipitation_mm_hr: number | null;
  wind_kph: number | null;
  visibility_km: number | null;
  severity: string;
  summary: string;
  source: string;
  observed_at: string;
  retrieved_at: string;
  warnings: string[];
}

export interface Item {
  id: string;
  name: string;
  category: string;
  unit_of_measure: string;
}

export interface Supplier {
  id: string;
  organization_id: string;
  name: string;
  location_name: string;
  lat: number;
  lng: number;
  contact_phone: string;
  status: string;
}

export interface InventoryRecord {
  id: string;
  supplier_id: string;
  supplier_name: string;
  supplier_org_id: string;
  item_id: string;
  item_name: string;
  unit_of_measure: string;
  category: string;
  location_name: string;
  lat: number;
  lng: number;
  quantity_available: number;
  readiness_status: 'ready' | 'reserved' | 'unconfirmed';
  last_confirmed_at: string;
  updated_at: string;
  is_fresh: boolean;
  age_hours: number;
}

export interface Vehicle {
  id: string;
  organization_id: string;
  callsign: string;
  vehicle_type: string;
  max_capacity_units: number;
  suitability_notes: string;
  status: 'available' | 'assigned' | 'in_transit' | 'unavailable';
  location_name: string;
  lat: number;
  lng: number;
  location_source: string;
  location_updated_at: string;
  is_location_fresh: boolean;
  location_age_hours: number;
}

export interface SupplyRequest {
  id: string;
  incident_id: string;
  requester_id: string;
  requester_name: string;
  organization_id: string;
  organization_name: string;
  item_id: string;
  item_name: string;
  unit_of_measure: string;
  quantity: number;
  urgency: 'critical' | 'high' | 'medium' | 'low';
  location_name: string;
  lat: number;
  lng: number;
  notes: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface RoadCondition {
  id: string;
  incident_id: string;
  segment_id: string;
  road_name: string;
  condition_type: string;
  severity: 'closed' | 'hazardous';
  reason: string;
  source: string;
  status: 'active' | 'cleared' | 'expired';
  start_lat: number;
  start_lng: number;
  end_lat: number;
  end_lng: number;
  observed_at: string;
}

export interface RoadSegmentMeta {
  id: string;
  name: string;
  from_node: string;
  to_node: string;
  start_lat: number;
  start_lng: number;
  end_lat: number;
  end_lng: number;
  distance_km: number;
}

export interface AgentRunOutput {
  agent_name: string;
  status: 'success' | 'partial' | 'needs_review' | 'failed';
  summary: string;
  findings: Record<string, unknown>[];
  recommendations: Record<string, unknown>[];
  warnings: string[];
  source_references: string[];
  observed_at: string;
  generated_at: string;
  confidence_or_uncertainty: string;
}

export interface AgentRunEntry {
  id: string;
  agent_name: string;
  status: 'success' | 'partial' | 'needs_review' | 'failed';
  started_at: string;
  completed_at: string;
  error_summary: string | null;
  output?: AgentRunOutput;
  output_summary?: AgentRunOutput;
}

export interface DeliveryProposal {
  id: string;
  request_id: string;
  inventory_record_id: string | null;
  vehicle_id: string | null;
  route_reference: string;
  route_geometry: [number, number][];
  route_distance_km: number | null;
  route_eta_minutes: number | null;
  route_source: string;
  proposed_quantity: number;
  requested_quantity: number;
  is_partial: boolean;
  status: 'pending_review' | 'needs_review' | 'approved' | 'rejected' | 'superseded';
  rationale: string;
  warnings: string[];
  agent_summary: {
    weather: WeatherSnapshot;
    agent_runs: AgentRunEntry[];
  };
  created_at: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_note: string | null;
  request_location: string;
  urgency: string;
  item_name: string;
  unit_of_measure: string;
  supplier_name: string | null;
  vehicle_callsign: string | null;
}

export interface DeliveryEvent {
  id: string;
  assignment_id: string;
  status: string;
  lat: number | null;
  lng: number | null;
  note: string;
  actor_id: string;
  actor_name: string;
  actor_role: string;
  occurred_at: string;
}

export interface DeliveryAssignment {
  id: string;
  proposal_id: string;
  request_id: string;
  inventory_record_id: string;
  vehicle_id: string;
  approved_quantity: number;
  requested_quantity: number;
  approved_by: string;
  approved_by_name: string;
  approved_at: string;
  status: string;
  assigned_at: string;
  updated_at: string;
  destination_name: string;
  dest_lat: number;
  dest_lng: number;
  urgency: string;
  item_name: string;
  unit_of_measure: string;
  supplier_name: string;
  origin_lat: number;
  origin_lng: number;
  vehicle_callsign: string;
  vehicle_type: string;
  route_reference: string;
  route_geometry: [number, number][];
  route_distance_km: number | null;
  route_eta_minutes: number | null;
  events: DeliveryEvent[];
}

export interface OperationalMetrics {
  total_requests: number;
  unassigned_urgent_requests: number;
  fulfilment_coverage_pct: number;
  assignment_completion_rate_pct: number;
  inventory_freshness_pct: number;
  stale_inventory_count: number;
  stale_vehicle_count: number;
  active_road_closures_count: number;
  delayed_or_blocked_deliveries: number;
  total_exceptions: number;
  audit_events_count: number;
  agent_runs_count: number;
}

export interface AuditEvent {
  id: string;
  actor_id: string;
  actor_name: string | null;
  actor_role: string;
  action: string;
  entity_type: string;
  entity_id: string;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  occurred_at: string;
}

export interface IncidentOverview {
  incident: Incident;
  weather: WeatherSnapshot;
  requests: SupplyRequest[];
  inventory: InventoryRecord[];
  suppliers: Supplier[];
  vehicles: Vehicle[];
  road_conditions: RoadCondition[];
  road_graph: {
    nodes: { id: string; name: string; lat: number; lng: number }[];
    segments: RoadSegmentMeta[];
  };
  metrics: OperationalMetrics;
  simulation_flags: {
    simulate_weather_outage: boolean;
    simulate_routing_outage: boolean;
    simulate_malformed_agent: boolean;
    use_live_weather: boolean;
  };
  proposals: DeliveryProposal[];
  assignments: DeliveryAssignment[];
  agent_runs: AgentRunEntry[];
}

