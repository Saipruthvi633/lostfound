import { useState } from 'react';
import { X } from 'lucide-react';
import type {
  DeliveryAssignment,
  DeliveryProposal,
  InventoryRecord,
  Item,
  RoadSegmentMeta,
  Supplier,
  Vehicle,
} from '../types';

export function NewRequestModal({
  items,
  nodes,
  onClose,
  onSubmit,
}: {
  items: Item[];
  nodes: { id: string; name: string; lat: number; lng: number }[];
  onClose: () => void;
  onSubmit: (data: {
    item_id: string;
    quantity: number;
    urgency: string;
    location_name: string;
    lat: number;
    lng: number;
    notes: string;
  }) => Promise<void>;
}) {
  const [itemId, setItemId] = useState(items[0]?.id || 'itm_water');
  const [quantity, setQuantity] = useState('500');
  const [urgency, setUrgency] = useState('critical');
  const [selectedNode, setSelectedNode] = useState(nodes[7]?.id || nodes[0]?.id || '');
  const [customLoc, setCustomLoc] = useState('');
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState(false);

  const nodeObj = nodes.find((n) => n.id === selectedNode) || nodes[0];

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await onSubmit({
        item_id: itemId,
        quantity: Number(quantity),
        urgency,
        location_name: customLoc.trim() || nodeObj?.name || 'Field Drop Zone',
        lat: nodeObj?.lat ?? 16.472,
        lng: nodeObj?.lng ?? 80.658,
        notes,
      });
      onClose();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Submit Supply Request">
      <form className="modal-box" onSubmit={handleSubmit}>
        <div className="modal-header">
          <h3>Submit Supply Request</h3>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>
        <label>
          Supply Item
          <select value={itemId} onChange={(e) => setItemId(e.target.value)} required>
            {items.map((it) => (
              <option key={it.id} value={it.id}>
                {it.name} ({it.unit_of_measure})
              </option>
            ))}
          </select>
        </label>
        <div className="form-grid-2">
          <label>
            Quantity
            <input
              type="number"
              min="1"
              step="any"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              required
            />
          </label>
          <label>
            Urgency
            <select value={urgency} onChange={(e) => setUrgency(e.target.value)}>
              <option value="critical">CRITICAL</option>
              <option value="high">HIGH</option>
              <option value="medium">MEDIUM</option>
              <option value="low">LOW</option>
            </select>
          </label>
        </div>
        <label>
          Target Area / Hub
          <select value={selectedNode} onChange={(e) => setSelectedNode(e.target.value)}>
            {nodes.map((n) => (
              <option key={n.id} value={n.id}>
                {n.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Location Label Override (optional)
          <input
            type="text"
            placeholder={nodeObj?.name || 'e.g., Ward 7 School Shelter'}
            value={customLoc}
            onChange={(e) => setCustomLoc(e.target.value)}
          />
        </label>
        <label>
          Field Notes
          <textarea
            rows={2}
            placeholder="Displaced count, access notes..."
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </label>
        <div className="modal-actions">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="btn-primary" disabled={busy}>
            {busy ? 'Submitting...' : 'Create Request'}
          </button>
        </div>
      </form>
    </div>
  );
}

export function NewClosureModal({
  segments,
  onClose,
  onSubmit,
}: {
  segments: RoadSegmentMeta[];
  onClose: () => void;
  onSubmit: (data: {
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
  }) => Promise<void>;
}) {
  const [segId, setSegId] = useState(segments[4]?.id || segments[0]?.id || '');
  const [condType, setCondType] = useState('flooded');
  const [severity, setSeverity] = useState<'closed' | 'hazardous'>('closed');
  const [reason, setReason] = useState('Bridge approach submerged by rising floodwater');
  const [source, setSource] = useState('Coordinator Field Report');
  const [busy, setBusy] = useState(false);

  const seg = segments.find((s) => s.id === segId) || segments[0];

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!seg) return;
    setBusy(true);
    try {
      await onSubmit({
        segment_id: seg.id,
        road_name: seg.name,
        condition_type: condType,
        severity,
        reason,
        source,
        start_lat: seg.start_lat,
        start_lng: seg.start_lng,
        end_lat: seg.end_lat,
        end_lng: seg.end_lng,
      });
      onClose();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Report Road Closure">
      <form className="modal-box" onSubmit={handleSubmit}>
        <div className="modal-header">
          <h3>Report Road Closure / Hazard</h3>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>
        <label>
          Road Segment
          <select value={segId} onChange={(e) => setSegId(e.target.value)}>
            {segments.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} ({s.distance_km} km)
              </option>
            ))}
          </select>
        </label>
        <div className="form-grid-2">
          <label>
            Condition Type
            <select value={condType} onChange={(e) => setCondType(e.target.value)}>
              <option value="flooded">Flooded</option>
              <option value="bridge_damaged">Bridge Damaged</option>
              <option value="landslide">Landslide</option>
              <option value="debris">Debris</option>
              <option value="restricted">Restricted</option>
            </select>
          </label>
          <label>
            Severity
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value as 'closed' | 'hazardous')}
            >
              <option value="closed">CLOSED (Impassable)</option>
              <option value="hazardous">HAZARDOUS (Caution)</option>
            </select>
          </label>
        </div>
        <label>
          Reason
          <input type="text" value={reason} onChange={(e) => setReason(e.target.value)} required />
        </label>
        <label>
          Source Attribution
          <input type="text" value={source} onChange={(e) => setSource(e.target.value)} required />
        </label>
        <div className="modal-actions">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="btn-danger" disabled={busy}>
            {busy ? 'Recording...' : 'Publish Road Condition'}
          </button>
        </div>
      </form>
    </div>
  );
}

export function EditApproveModal({
  proposal,
  inventory,
  vehicles,
  onClose,
  onSubmit,
}: {
  proposal: DeliveryProposal;
  inventory: InventoryRecord[];
  vehicles: Vehicle[];
  onClose: () => void;
  onSubmit: (data: {
    decision: 'edit_approve' | 'reject';
    edited_quantity?: number;
    edited_inventory_record_id?: string;
    edited_vehicle_id?: string;
    note: string;
  }) => Promise<void>;
}) {
  const [qty, setQty] = useState(String(proposal.proposed_quantity || proposal.requested_quantity));
  const [invId, setInvId] = useState(proposal.inventory_record_id || '');
  const [vehId, setVehId] = useState(proposal.vehicle_id || '');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  const matchingInv = inventory.filter((i) => i.item_name === proposal.item_name);

  async function handleApprove(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await onSubmit({
        decision: 'edit_approve',
        edited_quantity: Number(qty),
        edited_inventory_record_id: invId || undefined,
        edited_vehicle_id: vehId || undefined,
        note,
      });
      onClose();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Edit Proposal">
      <form className="modal-box" onSubmit={handleApprove}>
        <div className="modal-header">
          <h3>Edit & Approve Proposal</h3>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>
        <p className="muted-sm">
          Request: <strong>{proposal.requested_quantity} {proposal.unit_of_measure}</strong> of{' '}
          <strong>{proposal.item_name}</strong> for {proposal.request_location}
        </p>
        <label>
          Source Inventory Record
          <select value={invId} onChange={(e) => setInvId(e.target.value)} required>
            <option value="">-- Select Inventory --</option>
            {matchingInv.map((i) => (
              <option key={i.id} value={i.id}>
                {i.supplier_name} — {i.quantity_available} {i.unit_of_measure} (
                {i.is_fresh ? 'FRESH' : 'STALE'})
              </option>
            ))}
          </select>
        </label>
        <label>
          Assigned Vehicle
          <select value={vehId} onChange={(e) => setVehId(e.target.value)} required>
            <option value="">-- Select Vehicle --</option>
            {vehicles.map((v) => (
              <option key={v.id} value={v.id}>
                {v.callsign} ({v.status}, cap {v.max_capacity_units})
              </option>
            ))}
          </select>
        </label>
        <label>
          Approved Quantity ({proposal.unit_of_measure})
          <input
            type="number"
            min="1"
            step="any"
            value={qty}
            onChange={(e) => setQty(e.target.value)}
            required
          />
        </label>
        <label>
          Coordinator Decision Note
          <input
            type="text"
            placeholder="Reason for adjustment / dispatch note"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </label>
        <div className="modal-actions">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="btn-primary" disabled={busy}>
            {busy ? 'Saving...' : 'Save & Approve Dispatch'}
          </button>
        </div>
      </form>
    </div>
  );
}

export function UpdateInventoryModal({
  suppliers,
  items,
  onClose,
  onSubmit,
}: {
  suppliers: Supplier[];
  items: Item[];
  onClose: () => void;
  onSubmit: (data: {
    supplier_id: string;
    item_id: string;
    quantity_available: number;
    readiness_status: string;
    confirm_now: boolean;
  }) => Promise<void>;
}) {
  const [supplierId, setSupplierId] = useState(suppliers[0]?.id || '');
  const [itemId, setItemId] = useState(items[0]?.id || '');
  const [qty, setQty] = useState('500');
  const [readiness, setReadiness] = useState('ready');
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await onSubmit({
        supplier_id: supplierId,
        item_id: itemId,
        quantity_available: Number(qty),
        readiness_status: readiness,
        confirm_now: true,
      });
      onClose();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Update Stock">
      <form className="modal-box" onSubmit={handleSubmit}>
        <div className="modal-header">
          <h3>Update / Confirm Supplier Stock</h3>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>
        <label>
          Supplier Warehouse
          <select value={supplierId} onChange={(e) => setSupplierId(e.target.value)}>
            {suppliers.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Item
          <select value={itemId} onChange={(e) => setItemId(e.target.value)}>
            {items.map((it) => (
              <option key={it.id} value={it.id}>
                {it.name} ({it.unit_of_measure})
              </option>
            ))}
          </select>
        </label>
        <div className="form-grid-2">
          <label>
            Available Quantity
            <input
              type="number"
              min="0"
              step="any"
              value={qty}
              onChange={(e) => setQty(e.target.value)}
              required
            />
          </label>
          <label>
            Readiness Status
            <select value={readiness} onChange={(e) => setReadiness(e.target.value)}>
              <option value="ready">READY</option>
              <option value="reserved">RESERVED</option>
              <option value="unconfirmed">UNCONFIRMED</option>
            </select>
          </label>
        </div>
        <div className="modal-actions">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="btn-primary" disabled={busy}>
            {busy ? 'Saving...' : 'Confirm & Save Stock'}
          </button>
        </div>
      </form>
    </div>
  );
}

export function UpdateDeliveryModal({
  assignment,
  onClose,
  onSubmit,
}: {
  assignment: DeliveryAssignment;
  onClose: () => void;
  onSubmit: (data: { status: string; note: string }) => Promise<void>;
}) {
  const options =
    assignment.status === 'assigned'
      ? ['en_route', 'delayed', 'blocked', 'cancelled']
      : ['completed', 'partial_completed', 'delayed', 'blocked', 'en_route', 'cancelled'];

  const [status, setStatus] = useState(options[0]);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await onSubmit({ status, note });
      onClose();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Update Delivery">
      <form className="modal-box" onSubmit={handleSubmit}>
        <div className="modal-header">
          <h3>Update Delivery Status ({assignment.vehicle_callsign})</h3>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>
        <p className="muted-sm">
          Destination: <strong>{assignment.destination_name}</strong> · Current:{' '}
          <strong>{assignment.status.toUpperCase()}</strong>
        </p>
        <label>
          Next Status
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            {options.map((o) => (
              <option key={o} value={o}>
                {o.toUpperCase()}
              </option>
            ))}
          </select>
        </label>
        <label>
          Driver / Dispatch Note
          <input
            type="text"
            placeholder="e.g., Detour clear, handed over to shelter lead"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            required
          />
        </label>
        <div className="modal-actions">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="btn-primary" disabled={busy}>
            {busy ? 'Updating...' : 'Record Delivery Event'}
          </button>
        </div>
      </form>
    </div>
  );
}

export function NewIncidentModal({
  onClose,
  onSubmit,
}: {
  onClose: () => void;
  onSubmit: (data: {
    name: string;
    incident_type: string;
    area_name: string;
    center_lat: number;
    center_lng: number;
  }) => Promise<void>;
}) {
  const [name, setName] = useState('');
  const [incidentType, setIncidentType] = useState('Flood');
  const [areaName, setAreaName] = useState('Riverbend Valley & Delta (Synthetic)');
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await onSubmit({
        name,
        incident_type: incidentType,
        area_name: areaName,
        center_lat: 16.5062,
        center_lng: 80.648,
      });
      onClose();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Create Incident">
      <form className="modal-box" onSubmit={handleSubmit}>
        <div className="modal-header">
          <h3>Create Emergency Incident</h3>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>
        <label>
          Incident Name
          <input
            type="text"
            placeholder="e.g., East Delta Flash Flood Drill [SIMULATED]"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />
        </label>
        <div className="form-grid-2">
          <label>
            Incident Type
            <select value={incidentType} onChange={(e) => setIncidentType(e.target.value)}>
              <option value="Flood">Flood</option>
              <option value="Cyclone">Cyclone</option>
              <option value="Landslide">Landslide</option>
              <option value="Supply Disruption">Supply Disruption</option>
            </select>
          </label>
          <label>
            Area Name
            <input
              type="text"
              value={areaName}
              onChange={(e) => setAreaName(e.target.value)}
              required
            />
          </label>
        </div>
        <div className="modal-actions">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="btn-primary" disabled={busy}>
            {busy ? 'Creating...' : 'Create Incident'}
          </button>
        </div>
      </form>
    </div>
  );
}

export function NewVehicleModal({
  nodes,
  onClose,
  onSubmit,
}: {
  nodes: { id: string; name: string; lat: number; lng: number }[];
  onClose: () => void;
  onSubmit: (data: {
    callsign: string;
    vehicle_type: string;
    max_capacity_units: number;
    suitability_notes: string;
    location_name: string;
    lat: number;
    lng: number;
  }) => Promise<void>;
}) {
  const [callsign, setCallsign] = useState('');
  const [vehicleType, setVehicleType] = useState('4x4 Relief Utility Truck');
  const [capacity, setCapacity] = useState('1200');
  const [notes, setNotes] = useState('High water clearance');
  const [nodeId, setNodeId] = useState(nodes[3]?.id || nodes[0]?.id || '');
  const [busy, setBusy] = useState(false);

  const nodeObj = nodes.find((n) => n.id === nodeId) || nodes[0];

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await onSubmit({
        callsign,
        vehicle_type: vehicleType,
        max_capacity_units: Number(capacity),
        suitability_notes: notes,
        location_name: nodeObj?.name || 'Central Staging',
        lat: nodeObj?.lat ?? 16.5062,
        lng: nodeObj?.lng ?? 80.648,
      });
      onClose();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Register Vehicle">
      <form className="modal-box" onSubmit={handleSubmit}>
        <div className="modal-header">
          <h3>Register Relief Vehicle</h3>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>
        <div className="form-grid-2">
          <label>
            Callsign
            <input
              type="text"
              placeholder="e.g., TRUCK-DELTA"
              value={callsign}
              onChange={(e) => setCallsign(e.target.value)}
              required
            />
          </label>
          <label>
            Max Capacity (units)
            <input
              type="number"
              min="1"
              step="any"
              value={capacity}
              onChange={(e) => setCapacity(e.target.value)}
              required
            />
          </label>
        </div>
        <label>
          Vehicle Type
          <input
            type="text"
            value={vehicleType}
            onChange={(e) => setVehicleType(e.target.value)}
            required
          />
        </label>
        <label>
          Staging Location
          <select value={nodeId} onChange={(e) => setNodeId(e.target.value)}>
            {nodes.map((n) => (
              <option key={n.id} value={n.id}>
                {n.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Suitability Notes
          <input type="text" value={notes} onChange={(e) => setNotes(e.target.value)} />
        </label>
        <div className="modal-actions">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="btn-primary" disabled={busy}>
            {busy ? 'Registering...' : 'Register Vehicle'}
          </button>
        </div>
      </form>
    </div>
  );
}

