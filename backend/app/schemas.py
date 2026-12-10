"""Pydantic schemas for ReliefGrid API requests, responses, and agent outputs."""

from typing import Any, Literal
from pydantic import BaseModel, Field


UserRole = Literal["coordinator", "supplier", "fleet", "requester", "admin"]
IncidentStatus = Literal["active", "monitoring", "closed"]
UrgencyLevel = Literal["critical", "high", "medium", "low"]
RequestStatus = Literal[
    "open", "proposed", "approved", "in_transit", "completed", "partial", "blocked", "cancelled"
]
ReadinessStatus = Literal["ready", "reserved", "unconfirmed"]
VehicleStatus = Literal["available", "assigned", "in_transit", "unavailable"]
RoadConditionType = Literal["flooded", "bridge_damaged", "landslide", "debris", "restricted"]
RoadSeverity = Literal["closed", "hazardous"]
RoadConditionStatus = Literal["active", "cleared", "expired"]
ProposalStatus = Literal["pending_review", "needs_review", "approved", "rejected", "superseded"]
AssignmentStatus = Literal[
    "assigned", "en_route", "delayed", "blocked", "completed", "partial_completed", "cancelled"
]
AgentRunStatus = Literal["success", "partial", "needs_review", "failed"]


class ErrorDetail(BaseModel):
    """Structured API error field detail."""

    field: str | None = None
    issue: str


class ErrorResponse(BaseModel):
    """Unified error response envelope."""

    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)
    trace_id: str


class IncidentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    incident_type: str = Field(min_length=2, max_length=60)
    area_name: str = Field(min_length=2, max_length=140)
    center_lat: float = Field(ge=-90, le=90)
    center_lng: float = Field(ge=-180, le=180)


class IncidentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=140)
    area_name: str | None = Field(default=None, min_length=2, max_length=140)
    status: IncidentStatus | None = None


class SupplyRequestCreate(BaseModel):
    item_id: str = Field(min_length=1)
    quantity: float = Field(gt=0)
    urgency: UrgencyLevel
    location_name: str = Field(min_length=2, max_length=140)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    notes: str = Field(default="", max_length=500)


class InventoryUpsert(BaseModel):
    supplier_id: str = Field(min_length=1)
    item_id: str = Field(min_length=1)
    quantity_available: float = Field(ge=0)
    readiness_status: ReadinessStatus = "ready"
    confirm_now: bool = True
    last_confirmed_at: str | None = None


class InventoryPatch(BaseModel):
    quantity_available: float | None = Field(default=None, ge=0)
    readiness_status: ReadinessStatus | None = None
    confirm_now: bool = True
    last_confirmed_at: str | None = None


class VehicleCreate(BaseModel):
    callsign: str = Field(min_length=2, max_length=60)
    vehicle_type: str = Field(min_length=2, max_length=60)
    max_capacity_units: float = Field(gt=0)
    suitability_notes: str = Field(default="", max_length=250)
    location_name: str = Field(min_length=2, max_length=140)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    status: VehicleStatus = "available"


class VehicleUpdate(BaseModel):
    status: VehicleStatus | None = None
    location_name: str | None = Field(default=None, min_length=2, max_length=140)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    location_source: str | None = None
    location_updated_at: str | None = None


class RoadConditionCreate(BaseModel):
    segment_id: str = Field(min_length=1, max_length=80)
    road_name: str = Field(min_length=2, max_length=140)
    condition_type: RoadConditionType
    severity: RoadSeverity = "closed"
    reason: str = Field(min_length=2, max_length=300)
    source: str = Field(default="Coordinator Report", min_length=2, max_length=100)
    start_lat: float = Field(ge=-90, le=90)
    start_lng: float = Field(ge=-180, le=180)
    end_lat: float = Field(ge=-90, le=90)
    end_lng: float = Field(ge=-180, le=180)
    expires_at: str | None = None


class RoadConditionUpdate(BaseModel):
    status: RoadConditionStatus


class ProposalDecision(BaseModel):
    decision: Literal["approve", "edit_approve", "reject"]
    edited_quantity: float | None = Field(default=None, gt=0)
    edited_vehicle_id: str | None = None
    edited_inventory_record_id: str | None = None
    note: str = Field(default="", max_length=500)


class DeliveryEventCreate(BaseModel):
    status: AssignmentStatus
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    note: str = Field(default="", max_length=400)


class SimulationFlagsUpdate(BaseModel):
    simulate_weather_outage: bool | None = None
    simulate_routing_outage: bool | None = None
    simulate_malformed_agent: bool | None = None
    use_live_weather: bool | None = None


class StructuredAgentOutput(BaseModel):
    """Mandatory validated schema for every specialist agent output (TRD 6.4)."""

    agent_name: str
    status: AgentRunStatus
    summary: str
    findings: list[dict[str, Any]] = Field(default_factory=list)
    recommendations: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_references: list[str] = Field(default_factory=list)
    observed_at: str
    generated_at: str
    confidence_or_uncertainty: str

