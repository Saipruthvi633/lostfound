import type {
  AuditEvent,
  DeliveryAssignment,
  DeliveryProposal,
  Incident,
  IncidentOverview,
  InventoryRecord,
  Item,
  Persona,
  RoadCondition,
  SupplyRequest,
  Vehicle,
} from './types';

export class ApiError extends Error {
  status: number;
  code: string;
  details: { field?: string | null; issue: string }[];
  traceId?: string;

  constructor(
    status: number,
    code: string,
    message: string,
    details: { field?: string | null; issue: string }[] = [],
    traceId?: string
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
    this.traceId = traceId;
  }
}

async function request<T>(
  path: string,
  userId: string,
  options: RequestInit & { idempotencyKey?: string } = {}
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (userId) {
    headers.set('X-User-Id', userId);
  }
  if (options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (options.idempotencyKey) {
    headers.set('Idempotency-Key', options.idempotencyKey);
  }

  const res = await fetch(`/api/v1${path}`, { ...options, headers });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;

  if (!res.ok) {
    throw new ApiError(
      res.status,
      data?.code || 'HTTP_ERROR',
      data?.message || `Request failed (${res.status})`,
      data?.details || [],
      data?.trace_id
    );
  }
  return data as T;
}

export const api = {
  getPersonas: () => request<Persona[]>('/auth/personas', ''),
  getIncidents: (userId: string) => request<Incident[]>('/incidents', userId),
  createIncident: (
    userId: string,
    body: {
      name: string;
      incident_type: string;
      area_name: string;
      center_lat: number;
      center_lng: number;
    }
  ) =>
    request<Incident>('/incidents', userId, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  getItems: (userId: string) => request<Item[]>('/items', userId),
  getOverview: (userId: string, incidentId: string) =>
    request<IncidentOverview>(`/incidents/${incidentId}/overview`, userId),

  createRequest: (
    userId: string,
    incidentId: string,
    body: {
      item_id: string;
      quantity: number;
      urgency: string;
      location_name: string;
      lat: number;
      lng: number;
      notes: string;
    }
  ) =>
    request<SupplyRequest>(`/incidents/${incidentId}/requests`, userId, {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  upsertInventory: (
    userId: string,
    body: {
      supplier_id: string;
      item_id: string;
      quantity_available: number;
      readiness_status: string;
      confirm_now: boolean;
    }
  ) =>
    request<InventoryRecord>('/inventory', userId, {
      method: 'PUT',
      body: JSON.stringify(body),
    }),

  patchInventory: (
    userId: string,
    inventoryId: string,
    body: { quantity_available?: number; readiness_status?: string; confirm_now?: boolean }
  ) =>
    request<InventoryRecord>(`/inventory/${inventoryId}`, userId, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),

  createVehicle: (
    userId: string,
    body: {
      callsign: string;
      vehicle_type: string;
      max_capacity_units: number;
      suitability_notes: string;
      location_name: string;
      lat: number;
      lng: number;
    }
  ) =>
    request<Vehicle>('/vehicles', userId, {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  updateVehicle: (
    userId: string,
    vehicleId: string,
    body: {
      status?: string;
      location_name?: string;
      lat?: number;
      lng?: number;
      location_source?: string;
    }
  ) =>
    request<Vehicle>(`/vehicles/${vehicleId}`, userId, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),

  createClosure: (
    userId: string,
    incidentId: string,
    body: {
      segment_id: string;
      road_name: string;
      condition_type: string;
      severity: 'closed' | 'hazardous';
      reason: string;
      source: string;
      start_lat: number;
      start_lng: number;
      end_lat: number;
      end_lng: number;
    }
  ) =>
    request<RoadCondition>(`/incidents/${incidentId}/closures`, userId, {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  updateClosure: (userId: string, rcId: string, status: 'active' | 'cleared') =>
    request<RoadCondition>(`/closures/${rcId}`, userId, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),

  generateProposal: (userId: string, requestId: string) =>
    request<DeliveryProposal>(`/requests/${requestId}/proposals`, userId, {
      method: 'POST',
      idempotencyKey: `prop-${requestId}-${Date.now()}`,
    }),

  decideProposal: (
    userId: string,
    proposalId: string,
    body: {
      decision: 'approve' | 'edit_approve' | 'reject';
      edited_quantity?: number;
      edited_vehicle_id?: string;
      edited_inventory_record_id?: string;
      note?: string;
    }
  ) =>
    request<{ proposal: DeliveryProposal; assignment: DeliveryAssignment | null }>(
      `/proposals/${proposalId}/decision`,
      userId,
      {
        method: 'POST',
        body: JSON.stringify(body),
        idempotencyKey: `dec-${proposalId}-${body.decision}-${Date.now()}`,
      }
    ),

  addDeliveryEvent: (
    userId: string,
    assignmentId: string,
    body: { status: string; note: string; lat?: number; lng?: number }
  ) =>
    request<DeliveryAssignment>(`/assignments/${assignmentId}/events`, userId, {
      method: 'POST',
      body: JSON.stringify(body),
      idempotencyKey: `evt-${assignmentId}-${body.status}-${Date.now()}`,
    }),

  getAudit: (userId: string) => request<AuditEvent[]>('/audit?limit=80', userId),

  updateSimulationFlags: (
    userId: string,
    body: Partial<IncidentOverview['simulation_flags']>
  ) =>
    request<IncidentOverview['simulation_flags']>('/admin/simulation-flags', userId, {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  resetDemo: (userId: string) =>
    request<{ status: string; incident_id: string }>('/admin/reset-demo', userId, {
      method: 'POST',
    }),
};

