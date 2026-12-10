import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertOctagon,
  AlertTriangle,
  Bot,
  CheckCircle2,
  ClipboardList,
  CloudRain,
  History,
  MapPin,
  Package,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Truck,
  UserCheck,
  XCircle,
} from 'lucide-react';
import { api, ApiError } from './api';
import {
  EditApproveModal,
  NewClosureModal,
  NewIncidentModal,
  NewRequestModal,
  NewVehicleModal,
  UpdateDeliveryModal,
  UpdateInventoryModal,
} from './components/ActionModals';
import { OperationalMap } from './components/OperationalMap';
import { SwarmTracePanel } from './components/SwarmTracePanel';
import type {
  AuditEvent,
  DeliveryAssignment,
  DeliveryProposal,
  Incident,
  IncidentOverview,
  Item,
  Persona,
} from './types';

type TabKey = 'command' | 'proposals' | 'resources' | 'deliveries' | 'audit';

export default function App() {
  const [personas, setPersonas] = useState<Persona[]>([]);
  const [activeUserId, setActiveUserId] = useState<string>('usr_coord');
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [incidentId, setIncidentId] = useState<string>('inc_flood_01');
  const [overview, setOverview] = useState<IncidentOverview | null>(null);
  const [items, setItems] = useState<Item[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [activeTab, setActiveTab] = useState<TabKey>('command');
  const [selectedProposalId, setSelectedProposalId] = useState<string | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);

  // Modals
  const [showNewIncident, setShowNewIncident] = useState(false);
  const [showNewVehicle, setShowNewVehicle] = useState(false);
  const [showNewReq, setShowNewReq] = useState(false);
  const [showNewClosure, setShowNewClosure] = useState(false);
  const [showUpsertInv, setShowUpsertInv] = useState(false);
  const [editingProposal, setEditingProposal] = useState<DeliveryProposal | null>(null);
  const [updatingAssignment, setUpdatingAssignment] = useState<DeliveryAssignment | null>(null);

  const activePersona = useMemo(
    () => personas.find((p) => p.id === activeUserId) || null,
    [personas, activeUserId]
  );

  const notify = (msg: string) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg((prev) => (prev === msg ? null : prev)), 4500);
  };

  const refreshData = useCallback(async () => {
    try {
      setErrorBanner(null);
      const [incList, ov, itemList, audits] = await Promise.all([
        api.getIncidents(activeUserId),
        api.getOverview(activeUserId, incidentId),
        api.getItems(activeUserId),
        api.getAudit(activeUserId),
      ]);
      setIncidents(incList);
      setOverview(ov);
      setItems(itemList);
      setAuditEvents(audits);
      if (ov.proposals.length > 0 && !selectedProposalId) {
        setSelectedProposalId(ov.proposals[0].id);
      }
    } catch (err) {
      const msg = err instanceof ApiError ? `${err.code}: ${err.message}` : String(err);
      setErrorBanner(msg);
    } finally {
      setLoading(false);
    }
  }, [activeUserId, incidentId, selectedProposalId]);

  useEffect(() => {
    api
      .getPersonas()
      .then((list) => {
        setPersonas(list);
        if (list.length > 0) {
          setActiveUserId((cur) => (list.some((p) => p.id === cur) ? cur : list[0].id));
        }
      })
      .catch((err) => setErrorBanner(String(err)));
  }, []);

  useEffect(() => {
    refreshData();
  }, [refreshData]);

  const selectedProposal = useMemo(
    () => overview?.proposals.find((p) => p.id === selectedProposalId) || overview?.proposals[0] || null,
    [overview, selectedProposalId]
  );

  async function runAction<T>(label: string, fn: () => Promise<T>): Promise<T | null> {
    setBusyAction(label);
    setErrorBanner(null);
    try {
      const res = await fn();
      await refreshData();
      return res;
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? `[${err.status} ${err.code}] ${err.message}`
          : String(err);
      setErrorBanner(msg);
      return null;
    } finally {
      setBusyAction(null);
    }
  }

  async function handleGenerateProposal(requestId: string) {
    const prop = await runAction(`prop:${requestId}`, () =>
      api.generateProposal(activeUserId, requestId)
    );
    if (prop) {
      setSelectedProposalId(prop.id);
      setActiveTab('proposals');
      notify(`Swarm generated proposal (${prop.status.toUpperCase()}) — awaiting human review.`);
    }
  }

  async function handleDecision(
    proposalId: string,
    decision: 'approve' | 'edit_approve' | 'reject',
    extras?: {
      edited_quantity?: number;
      edited_vehicle_id?: string;
      edited_inventory_record_id?: string;
      note?: string;
    }
  ) {
    const res = await runAction(`dec:${proposalId}`, () =>
      api.decideProposal(activeUserId, proposalId, { decision, ...extras })
    );
    if (res) {
      notify(
        decision === 'reject'
          ? 'Proposal rejected and audited.'
          : 'Dispatch approved! Delivery assignment created and audited.'
      );
    }
  }

  if (loading && !overview) {
    return (
      <div className="app-shell" style={{ padding: 40, textAlign: 'center' }}>
        <h2>Loading ReliefGrid Command Center...</h2>
      </div>
    );
  }

  const m = overview?.metrics;
  const w = overview?.weather;

  return (
    <div className="app-shell">
      <div className="disclaimer-bar">
        <span>
          <strong>DECISION-SUPPORT PROTOTYPE:</strong> All scenario data is{' '}
          <strong>SIMULATED</strong>. Routes are advisory; human coordinators retain dispatch
          authority.
        </span>
        {activePersona && (
          <span>
            Active Role: <strong>{activePersona.role.toUpperCase()}</strong> ({activePersona.organization_name})
          </span>
        )}
      </div>

      <header className="topbar">
        <div className="brand">
          <div className="brand-icon">
            <ShieldCheck size={20} />
          </div>
          <div>
            <h1>ReliefGrid — Emergency Supply Chain Swarm</h1>
            <p>
              {overview?.incident.name} · {overview?.incident.area_name}
            </p>
          </div>
        </div>

        <div className="topbar-controls">
          {incidents.length > 0 && (
            <div className="persona-picker" title="Active Incident">
              <select
                aria-label="Active Incident"
                value={incidentId}
                onChange={(e) => {
                  setSelectedProposalId(null);
                  setIncidentId(e.target.value);
                }}
              >
                {incidents.map((inc) => (
                  <option key={inc.id} value={inc.id}>
                    {inc.name}
                  </option>
                ))}
              </select>
            </div>
          )}
          <button
            type="button"
            className="btn-secondary"
            onClick={() => setShowNewIncident(true)}
          >
            <Plus size={14} /> New Incident
          </button>
          <div className="persona-picker" title="Switch active user persona to test server-side RBAC">
            <UserCheck size={15} className="icon-ok" />
            <select
              aria-label="Active Persona"
              value={activeUserId}
              onChange={(e) => setActiveUserId(e.target.value)}
            >
              {personas.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.display_name} [{p.role.toUpperCase()}]
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => refreshData()}
            disabled={!!busyAction}
          >
            <RefreshCw size={14} /> Refresh
          </button>
        </div>
      </header>

      {m && (
        <section className="metrics-strip" aria-label="Operational Metrics">
          <div className="metric-card">
            <div className="metric-label">Requests (Urgent Open)</div>
            <div className="metric-value">
              {m.total_requests} ({m.unassigned_urgent_requests})
            </div>
          </div>
          <div className="metric-card">
            <div className="metric-label">Fulfilment Coverage</div>
            <div className="metric-value">{m.fulfilment_coverage_pct}%</div>
          </div>
          <div className="metric-card">
            <div className="metric-label">Inventory Freshness</div>
            <div className="metric-value">{m.inventory_freshness_pct}%</div>
          </div>
          <div className="metric-card">
            <div className="metric-label">Active Closures</div>
            <div className="metric-value">{m.active_road_closures_count}</div>
          </div>
          <div className="metric-card">
            <div className="metric-label">Exceptions Flagged</div>
            <div className="metric-value" style={{ color: m.total_exceptions > 0 ? '#fbbf24' : '#34d399' }}>
              {m.total_exceptions}
            </div>
          </div>
          <div className="metric-card">
            <div className="metric-label">Audit Events / Runs</div>
            <div className="metric-value">
              {m.audit_events_count} / {m.agent_runs_count}
            </div>
          </div>
        </section>
      )}

      <nav className="tabs-bar" aria-label="Workspace Sections">
        <div className="tabs-list">
          <button
            type="button"
            className={`tab-btn ${activeTab === 'command' ? 'active' : ''}`}
            onClick={() => setActiveTab('command')}
          >
            <MapPin size={15} /> Command Map & Queue
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'proposals' ? 'active' : ''}`}
            onClick={() => setActiveTab('proposals')}
          >
            <Bot size={15} /> Proposals & Swarm ({overview?.proposals.length || 0})
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'resources' ? 'active' : ''}`}
            onClick={() => setActiveTab('resources')}
          >
            <Package size={15} /> Inventory & Fleet
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'deliveries' ? 'active' : ''}`}
            onClick={() => setActiveTab('deliveries')}
          >
            <Truck size={15} /> Deliveries ({overview?.assignments.length || 0})
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'audit' ? 'active' : ''}`}
            onClick={() => setActiveTab('audit')}
          >
            <History size={15} /> Audit & Demo Controls
          </button>
        </div>

        <div className="action-row" style={{ padding: '6px 0' }}>
          <button type="button" className="btn-primary" onClick={() => setShowNewReq(true)}>
            <Plus size={14} /> New Request
          </button>
          <button type="button" className="btn-danger" onClick={() => setShowNewClosure(true)}>
            <AlertOctagon size={14} /> Report Closure
          </button>
        </div>
      </nav>

      <main className="main-content">
        {errorBanner && (
          <div className="banner banner-err" role="alert">
            <XCircle size={16} />
            <span>{errorBanner}</span>
            <button type="button" className="link-btn" onClick={() => setErrorBanner(null)}>
              Dismiss
            </button>
          </div>
        )}
        {toastMsg && (
          <div className="banner" style={{ background: 'rgba(16,185,129,0.16)', border: '1px solid rgba(16,185,129,0.45)', color: '#a7f3d0' }}>
            <CheckCircle2 size={16} />
            <span>{toastMsg}</span>
          </div>
        )}

        {w && (
          <div className={`weather-strip ${w.status !== 'ok' ? 'degraded' : ''}`}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <CloudRain size={18} className={w.status === 'ok' ? 'icon-warn' : 'icon-err'} />
              <div>
                <strong>{w.condition}</strong> · {w.summary}
              </div>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span className={`badge ${w.is_simulated ? 'badge-simulated' : 'badge-fresh'}`}>
                {w.source}
              </span>
              <span className="timestamp-tag">
                Observed: {new Date(w.observed_at).toLocaleTimeString()}
              </span>
            </div>
          </div>
        )}

        {overview && activeTab === 'command' && (
          <div className="grid-2col">
            <div>
              <OperationalMap
                centerLat={overview.incident.center_lat}
                centerLng={overview.incident.center_lng}
                requests={overview.requests}
                suppliers={overview.suppliers}
                vehicles={overview.vehicles}
                closures={overview.road_conditions}
                segments={overview.road_graph.segments}
                nodes={overview.road_graph.nodes}
                selectedProposal={selectedProposal}
                activeAssignments={overview.assignments}
              />

              <div className="panel">
                <div className="section-header-row">
                  <h3>
                    <AlertOctagon size={16} className="icon-err" /> Active & Recorded Road Conditions
                  </h3>
                  <button type="button" className="btn-xs" onClick={() => setShowNewClosure(true)}>
                    + Add Closure
                  </button>
                </div>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Road</th>
                      <th>Severity</th>
                      <th>Reason & Source</th>
                      <th>Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {overview.road_conditions.map((rc) => (
                      <tr key={rc.id}>
                        <td>
                          <strong>{rc.road_name}</strong>
                          <div className="muted-sm">{rc.condition_type}</div>
                        </td>
                        <td>
                          <span className={`badge badge-${rc.severity}`}>{rc.severity.toUpperCase()}</span>
                        </td>
                        <td>
                          <div>{rc.reason}</div>
                          <div className="muted-sm">
                            {rc.source} · {new Date(rc.observed_at).toLocaleTimeString()}
                          </div>
                        </td>
                        <td>
                          <span className={`badge badge-${rc.status}`}>{rc.status.toUpperCase()}</span>
                        </td>
                        <td>
                          {rc.status === 'active' ? (
                            <button
                              type="button"
                              className="btn-xs"
                              onClick={() =>
                                runAction(`rc:${rc.id}`, () =>
                                  api.updateClosure(activeUserId, rc.id, 'cleared')
                                )
                              }
                            >
                              Mark Cleared
                            </button>
                          ) : (
                            <button
                              type="button"
                              className="btn-xs"
                              onClick={() =>
                                runAction(`rc:${rc.id}`, () =>
                                  api.updateClosure(activeUserId, rc.id, 'active')
                                )
                              }
                            >
                              Re-open
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div>
              <div className="panel">
                <div className="section-header-row">
                  <h3>
                    <ClipboardList size={16} /> Supply Requests Queue
                  </h3>
                  <button type="button" className="btn-xs" onClick={() => setShowNewReq(true)}>
                    + Submit Need
                  </button>
                </div>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Urgency</th>
                      <th>Need & Location</th>
                      <th>Status</th>
                      <th>Swarm</th>
                    </tr>
                  </thead>
                  <tbody>
                    {overview.requests.map((req) => (
                      <tr key={req.id}>
                        <td>
                          <span className={`badge badge-${req.urgency}`}>
                            {req.urgency.toUpperCase()}
                          </span>
                        </td>
                        <td>
                          <strong>
                            {req.quantity} {req.unit_of_measure} {req.item_name}
                          </strong>
                          <div className="muted-sm">{req.location_name}</div>
                          {req.notes && <div className="muted-sm">{req.notes}</div>}
                        </td>
                        <td>
                          <span className={`badge badge-${req.status}`}>{req.status.toUpperCase()}</span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn-xs btn-ok"
                            disabled={
                              !!busyAction || req.status === 'completed' || req.status === 'cancelled'
                            }
                            onClick={() => handleGenerateProposal(req.id)}
                          >
                            <Bot size={12} />{' '}
                            {busyAction === `prop:${req.id}` ? 'Running...' : 'Propose Plan'}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {selectedProposal && (
                <div className="panel">
                  <div className="section-header-row">
                    <h3>Latest Selected Proposal</h3>
                    <button
                      type="button"
                      className="btn-xs"
                      onClick={() => setActiveTab('proposals')}
                    >
                      Open Full Review →
                    </button>
                  </div>
                  <p style={{ marginTop: 0 }}>{selectedProposal.rationale}</p>
                  {selectedProposal.warnings.length > 0 && (
                    <ul className="warning-list">
                      {selectedProposal.warnings.map((wmsg, i) => (
                        <li key={i}>
                          <AlertTriangle size={12} /> {wmsg}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
          </div>
        )}

        {overview && activeTab === 'proposals' && (
          <div className="grid-2col">
            <div className="panel">
              <div className="section-header-row">
                <h3>
                  <Bot size={16} /> Allocation & Route Proposals
                </h3>
                <span className="muted-sm">Human approval required before dispatch</span>
              </div>
              {overview.proposals.length === 0 ? (
                <div className="empty-state">
                  <Bot size={18} />
                  <span>
                    No proposals generated yet. Go to <strong>Command Map & Queue</strong> and click{' '}
                    <strong>Propose Plan</strong> on any request.
                  </span>
                </div>
              ) : (
                overview.proposals.map((prop) => {
                  const canDecide =
                    prop.status === 'pending_review' || prop.status === 'needs_review';
                  return (
                    <div
                      key={prop.id}
                      className={`proposal-card ${selectedProposal?.id === prop.id ? 'selected' : ''}`}
                      onClick={() => setSelectedProposalId(prop.id)}
                    >
                      <div className="section-header-row" style={{ marginBottom: 6 }}>
                        <div>
                          <strong>
                            {prop.proposed_quantity} / {prop.requested_quantity}{' '}
                            {prop.unit_of_measure} {prop.item_name}
                          </strong>{' '}
                          → {prop.request_location}
                        </div>
                        <div className="action-row">
                          {prop.is_partial && <span className="badge badge-partial">PARTIAL</span>}
                          <span className={`badge badge-${prop.status}`}>
                            {prop.status.toUpperCase()}
                          </span>
                        </div>
                      </div>

                      <div className="muted-sm" style={{ marginBottom: 6 }}>
                        Supplier: <strong>{prop.supplier_name || 'Unassigned'}</strong> · Vehicle:{' '}
                        <strong>{prop.vehicle_callsign || 'Unassigned'}</strong> · Route:{' '}
                        <strong>
                          {prop.route_distance_km != null
                            ? `${prop.route_distance_km} km (~${prop.route_eta_minutes} min)`
                            : prop.route_reference}
                        </strong>
                      </div>
                      <p style={{ margin: '6px 0', fontSize: 13 }}>{prop.rationale}</p>

                      {prop.warnings.length > 0 && (
                        <ul className="warning-list">
                          {prop.warnings.map((wmsg, idx) => (
                            <li key={idx}>
                              <AlertTriangle size={12} /> {wmsg}
                            </li>
                          ))}
                        </ul>
                      )}

                      {canDecide && (
                        <div className="action-row" style={{ marginTop: 10 }}>
                          <button
                            type="button"
                            className="btn-xs btn-ok"
                            onClick={(e) => {
                              e.stopPropagation();
                              handleDecision(prop.id, 'approve');
                            }}
                          >
                            <CheckCircle2 size={13} /> Approve Dispatch
                          </button>
                          <button
                            type="button"
                            className="btn-xs btn-warn"
                            onClick={(e) => {
                              e.stopPropagation();
                              setEditingProposal(prop);
                            }}
                          >
                            Edit & Approve
                          </button>
                          <button
                            type="button"
                            className="btn-xs"
                            onClick={(e) => {
                              e.stopPropagation();
                              handleDecision(prop.id, 'reject', {
                                note: 'Rejected during coordinator review',
                              });
                            }}
                          >
                            <XCircle size={13} /> Reject
                          </button>
                          <button
                            type="button"
                            className="btn-xs"
                            onClick={(e) => {
                              e.stopPropagation();
                              handleGenerateProposal(prop.request_id);
                            }}
                          >
                            <RefreshCw size={12} /> Re-evaluate
                          </button>
                        </div>
                      )}
                      {prop.reviewed_at && (
                        <div className="muted-sm" style={{ marginTop: 8 }}>
                          Reviewed at {new Date(prop.reviewed_at).toLocaleString()} — {prop.review_note}
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>

            <div className="panel">
              <SwarmTracePanel
                runs={selectedProposal?.agent_summary?.agent_runs || overview.agent_runs}
                title={
                  selectedProposal
                    ? `Agent Trace for ${selectedProposal.item_name} (${selectedProposal.request_location})`
                    : 'Recent Swarm Traces'
                }
              />
            </div>
          </div>
        )}

        {overview && activeTab === 'resources' && (
          <div className="grid-2col">
            <div className="panel">
              <div className="section-header-row">
                <h3>
                  <Package size={16} /> Supplier Inventory Register
                </h3>
                <button type="button" className="btn-xs" onClick={() => setShowUpsertInv(true)}>
                  + Update / Add Stock
                </button>
              </div>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Item & Supplier</th>
                    <th>Available</th>
                    <th>Freshness</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {overview.inventory.map((inv) => (
                    <tr key={inv.id}>
                      <td>
                        <strong>{inv.item_name}</strong>
                        <div className="muted-sm">{inv.supplier_name}</div>
                      </td>
                      <td>
                        <strong>
                          {inv.quantity_available} {inv.unit_of_measure}
                        </strong>
                        <div>
                          <span className={`badge badge-${inv.readiness_status}`}>
                            {inv.readiness_status.toUpperCase()}
                          </span>
                        </div>
                      </td>
                      <td>
                        <span className={`badge ${inv.is_fresh ? 'badge-fresh' : 'badge-stale'}`}>
                          {inv.is_fresh ? 'FRESH' : `STALE (${inv.age_hours}h)`}
                        </span>
                        <div className="muted-sm">
                          {new Date(inv.last_confirmed_at).toLocaleString()}
                        </div>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="btn-xs btn-ok"
                          onClick={() =>
                            runAction(`confirm:${inv.id}`, () =>
                              api.patchInventory(activeUserId, inv.id, {
                                readiness_status: 'ready',
                                confirm_now: true,
                              })
                            )
                          }
                        >
                          Confirm Ready Now
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="panel">
              <div className="section-header-row">
                <h3>
                  <Truck size={16} /> Fleet & Vehicle Status
                </h3>
                <button type="button" className="btn-xs" onClick={() => setShowNewVehicle(true)}>
                  + Register Vehicle
                </button>
              </div>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Vehicle</th>
                    <th>Capacity</th>
                    <th>Location Freshness</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {overview.vehicles.map((veh) => (
                    <tr key={veh.id}>
                      <td>
                        <strong>{veh.callsign}</strong>
                        <div className="muted-sm">{veh.vehicle_type}</div>
                      </td>
                      <td>{veh.max_capacity_units} units</td>
                      <td>
                        <span
                          className={`badge ${
                            veh.is_location_fresh ? 'badge-fresh' : 'badge-stale'
                          }`}
                        >
                          {veh.is_location_fresh
                            ? 'FRESH'
                            : `STALE (${veh.location_age_hours}h)`}
                        </span>
                        <div className="muted-sm">
                          {veh.location_name} ({veh.location_source})
                        </div>
                      </td>
                      <td>
                        <select
                          aria-label={`Status for ${veh.callsign}`}
                          value={veh.status}
                          onChange={(e) =>
                            runAction(`veh:${veh.id}`, () =>
                              api.updateVehicle(activeUserId, veh.id, { status: e.target.value })
                            )
                          }
                          style={{
                            background: '#080f1d',
                            color: '#f1f5f9',
                            border: '1px solid #253552',
                            borderRadius: 6,
                            padding: '4px 6px',
                          }}
                        >
                          <option value="available">available</option>
                          <option value="assigned">assigned</option>
                          <option value="in_transit">in_transit</option>
                          <option value="unavailable">unavailable</option>
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {overview && activeTab === 'deliveries' && (
          <div className="panel">
            <div className="section-header-row">
              <h3>
                <Truck size={16} /> Approved Delivery Assignments
              </h3>
            </div>
            {overview.assignments.length === 0 ? (
              <div className="empty-state">
                <Truck size={18} />
                <span>No approved deliveries yet. Approve a proposal in Proposals & Swarm.</span>
              </div>
            ) : (
              overview.assignments.map((asg) => (
                <div key={asg.id} className="proposal-card">
                  <div className="section-header-row">
                    <div>
                      <strong>
                        {asg.vehicle_callsign} → {asg.destination_name}
                      </strong>{' '}
                      ({asg.approved_quantity} {asg.unit_of_measure} {asg.item_name})
                    </div>
                    <div className="action-row">
                      <span className={`badge badge-${asg.status}`}>{asg.status.toUpperCase()}</span>
                      {asg.status !== 'completed' &&
                        asg.status !== 'partial_completed' &&
                        asg.status !== 'cancelled' && (
                          <button
                            type="button"
                            className="btn-xs btn-ok"
                            onClick={() => setUpdatingAssignment(asg)}
                          >
                            Update Status
                          </button>
                        )}
                    </div>
                  </div>
                  <div className="muted-sm">
                    From {asg.supplier_name} · Approved by {asg.approved_by_name} at{' '}
                    {new Date(asg.approved_at).toLocaleString()}
                  </div>
                  <div className="muted-sm" style={{ marginTop: 4 }}>
                    Route: {asg.route_reference}
                  </div>
                  <ul className="warning-list" style={{ marginTop: 8 }}>
                    {asg.events.map((ev) => (
                      <li key={ev.id} style={{ color: '#cbd5e1' }}>
                        <span className={`badge badge-${ev.status}`}>{ev.status.toUpperCase()}</span>
                        <span>
                          {ev.note || 'Status recorded'} — <em>{ev.actor_name}</em> (
                          {new Date(ev.occurred_at).toLocaleTimeString()})
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))
            )}
          </div>
        )}

        {overview && activeTab === 'audit' && (
          <div className="grid-2col">
            <div className="panel">
              <div className="section-header-row">
                <h3>
                  <History size={16} /> Immutable Audit Trail
                </h3>
                <span className="muted-sm">Latest {auditEvents.length} events</span>
              </div>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Actor</th>
                    <th>Action</th>
                    <th>Target</th>
                  </tr>
                </thead>
                <tbody>
                  {auditEvents.map((ev) => (
                    <tr key={ev.id}>
                      <td className="muted-sm">{new Date(ev.occurred_at).toLocaleTimeString()}</td>
                      <td>
                        <strong>{ev.actor_name || ev.actor_id}</strong>
                        <div className="muted-sm">{ev.actor_role}</div>
                      </td>
                      <td>
                        <span className="badge badge-medium">{ev.action}</span>
                      </td>
                      <td className="muted-sm">
                        {ev.entity_type}: {ev.entity_id}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="panel">
              <div className="section-header-row">
                <h3>Demo Failure Simulation & Reset</h3>
              </div>
              <p className="muted-sm">
                Demonstrate TRD Section 11 degraded fallback states safely without crashing workflows
                (Coordinator/Admin only):
              </p>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginBottom: 18 }}>
                {(
                  [
                    ['simulate_weather_outage', 'Simulate Weather Provider Outage'],
                    ['simulate_routing_outage', 'Simulate Routing Provider Outage'],
                    ['simulate_malformed_agent', 'Simulate Malformed Agent Output (Schema Guard)'],
                    ['use_live_weather', 'Attempt Live Open-Meteo Weather Feed'],
                  ] as const
                ).map(([key, label]) => (
                  <label
                    key={key}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      background: '#17243d',
                      padding: '10px 12px',
                      borderRadius: 8,
                      border: '1px solid #253552',
                      cursor: 'pointer',
                    }}
                  >
                    <span>{label}</span>
                    <input
                      type="checkbox"
                      checked={overview.simulation_flags[key]}
                      onChange={(e) =>
                        runAction(`flag:${key}`, () =>
                          api.updateSimulationFlags(activeUserId, { [key]: e.target.checked })
                        )
                      }
                    />
                  </label>
                ))}
              </div>

              <button
                type="button"
                className="btn-danger"
                onClick={async () => {
                  const res = await runAction('reset', () => api.resetDemo(activeUserId));
                  if (res) {
                    setIncidentId(res.incident_id);
                    setSelectedProposalId(null);
                    notify('Demo database reset to initial synthetic flood scenario.');
                  }
                }}
              >
                <RotateCcw size={15} /> Reset & Reseed Demo Scenario
              </button>
            </div>
          </div>
        )}
      </main>

      {showNewIncident && (
        <NewIncidentModal
          onClose={() => setShowNewIncident(false)}
          onSubmit={async (body) => {
            const inc = await runAction('createInc', () => api.createIncident(activeUserId, body));
            if (inc) {
              setIncidentId(inc.id);
              setSelectedProposalId(null);
              notify(`Incident '${inc.name}' created.`);
            }
          }}
        />
      )}

      {showNewVehicle && overview && (
        <NewVehicleModal
          nodes={overview.road_graph.nodes}
          onClose={() => setShowNewVehicle(false)}
          onSubmit={async (body) => {
            const veh = await runAction('createVeh', () => api.createVehicle(activeUserId, body));
            if (veh) notify(`Vehicle ${veh.callsign} registered.`);
          }}
        />
      )}

      {showNewReq && overview && (
        <NewRequestModal
          items={items}
          nodes={overview.road_graph.nodes}
          onClose={() => setShowNewReq(false)}
          onSubmit={async (body) => {
            const created = await runAction('createReq', () =>
              api.createRequest(activeUserId, incidentId, body)
            );
            if (created) notify('Supply request submitted.');
          }}
        />
      )}

      {showNewClosure && overview && (
        <NewClosureModal
          segments={overview.road_graph.segments}
          onClose={() => setShowNewClosure(false)}
          onSubmit={async (body) => {
            const created = await runAction('createClosure', () =>
              api.createClosure(activeUserId, incidentId, body)
            );
            if (created) notify('Road condition published and active proposals flagged.');
          }}
        />
      )}

      {showUpsertInv && overview && (
        <UpdateInventoryModal
          suppliers={overview.suppliers}
          items={items}
          onClose={() => setShowUpsertInv(false)}
          onSubmit={async (body) => {
            const res = await runAction('upsertInv', () => api.upsertInventory(activeUserId, body));
            if (res) notify('Inventory record confirmed and updated.');
          }}
        />
      )}

      {editingProposal && overview && (
        <EditApproveModal
          proposal={editingProposal}
          inventory={overview.inventory}
          vehicles={overview.vehicles}
          onClose={() => setEditingProposal(null)}
          onSubmit={async (data) => {
            await handleDecision(editingProposal.id, 'edit_approve', data);
          }}
        />
      )}

      {updatingAssignment && (
        <UpdateDeliveryModal
          assignment={updatingAssignment}
          onClose={() => setUpdatingAssignment(null)}
          onSubmit={async (data) => {
            const res = await runAction(`evt:${updatingAssignment.id}`, () =>
              api.addDeliveryEvent(activeUserId, updatingAssignment.id, data)
            );
            if (res) notify(`Delivery updated to ${data.status.toUpperCase()}.`);
          }}
        />
      )}
    </div>
  );
}

