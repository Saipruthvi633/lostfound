import { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { AlertTriangle, Layers, Map as MapIcon } from 'lucide-react';
import type {
  DeliveryAssignment,
  DeliveryProposal,
  RoadCondition,
  RoadSegmentMeta,
  Supplier,
  SupplyRequest,
  Vehicle,
} from '../types';

interface OperationalMapProps {
  centerLat: number;
  centerLng: number;
  requests: SupplyRequest[];
  suppliers: Supplier[];
  vehicles: Vehicle[];
  closures: RoadCondition[];
  segments: RoadSegmentMeta[];
  nodes: { id: string; name: string; lat: number; lng: number }[];
  selectedProposal: DeliveryProposal | null;
  activeAssignments: DeliveryAssignment[];
  onSelectRequest?: (req: SupplyRequest) => void;
}

export function OperationalMap({
  centerLat,
  centerLng,
  requests,
  suppliers,
  vehicles,
  closures,
  segments,
  nodes,
  selectedProposal,
  activeAssignments,
  onSelectRequest,
}: OperationalMapProps) {
  const [mapMode, setMapMode] = useState<'leaflet' | 'tactical'>('leaflet');
  const [tileError, setTileError] = useState(false);
  const mapElRef = useRef<HTMLDivElement | null>(null);
  const mapInstanceRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  const activeClosureMap = useMemo(() => {
    const map = new Map<string, RoadCondition>();
    for (const c of closures) {
      if (c.status === 'active') {
        map.set(c.segment_id, c);
      }
    }
    return map;
  }, [closures]);

  // Initialize Leaflet instance when in leaflet mode
  useEffect(() => {
    if (mapMode !== 'leaflet' || !mapElRef.current) return;

    if (!mapInstanceRef.current) {
      const map = L.map(mapElRef.current, {
        center: [centerLat, centerLng],
        zoom: 12,
        zoomControl: true,
      });

      const tiles = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors',
        maxZoom: 18,
      });
      tiles.on('tileerror', () => setTileError(true));
      tiles.addTo(map);

      const group = L.layerGroup().addTo(map);
      mapInstanceRef.current = map;
      layerGroupRef.current = group;
    }

    return () => {
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
        layerGroupRef.current = null;
      }
    };
  }, [mapMode, centerLat, centerLng]);

  // Sync operational layers onto Leaflet map
  useEffect(() => {
    const group = layerGroupRef.current;
    if (mapMode !== 'leaflet' || !group) return;
    group.clearLayers();

    // 1. Road graph segments
    for (const seg of segments) {
      const cl = activeClosureMap.get(seg.id);
      const isClosed = cl?.severity === 'closed';
      const isHazard = cl?.severity === 'hazardous';
      L.polyline(
        [
          [seg.start_lat, seg.start_lng],
          [seg.end_lat, seg.end_lng],
        ],
        {
          color: isClosed ? '#ef4444' : isHazard ? '#f59e0b' : '#475569',
          weight: isClosed ? 6 : 3,
          dashArray: isClosed ? '8, 6' : undefined,
          opacity: isClosed ? 0.95 : 0.65,
        }
      )
        .bindPopup(
          `<strong>${seg.name}</strong> (${seg.distance_km} km)<br/>${
            cl ? `<b>${cl.severity.toUpperCase()}:</b> ${cl.reason}` : 'Open in demo graph'
          }`
        )
        .addTo(group);
    }

    // 2. Selected proposal route
    if (selectedProposal && selectedProposal.route_geometry.length > 1) {
      L.polyline(selectedProposal.route_geometry, {
        color: '#22d3ee',
        weight: 5,
        opacity: 0.95,
      })
        .bindPopup(
          `<strong>Proposed Route (${selectedProposal.status})</strong><br/>${selectedProposal.route_reference}`
        )
        .addTo(group);
    }

    // 3. Active assignments routes
    for (const asg of activeAssignments) {
      if (asg.route_geometry.length > 1 && asg.status !== 'completed' && asg.status !== 'cancelled') {
        L.polyline(asg.route_geometry, {
          color: '#10b981',
          weight: 4,
          dashArray: '4, 6',
          opacity: 0.85,
        })
          .bindPopup(`<strong>Active Delivery: ${asg.vehicle_callsign}</strong><br/>Status: ${asg.status}`)
          .addTo(group);
      }
    }

    // 4. Suppliers
    for (const sup of suppliers) {
      L.circleMarker([sup.lat, sup.lng], {
        radius: 9,
        color: '#0284c7',
        fillColor: '#38bdf8',
        fillOpacity: 0.95,
        weight: 2,
      })
        .bindPopup(`<strong>Supplier:</strong> ${sup.name}<br/>${sup.location_name}`)
        .addTo(group);
    }

    // 5. Vehicles
    for (const veh of vehicles) {
      L.circleMarker([veh.lat, veh.lng], {
        radius: 7,
        color: veh.is_location_fresh ? '#059669' : '#d97706',
        fillColor: veh.is_location_fresh ? '#34d399' : '#fbbf24',
        fillOpacity: 0.95,
        weight: 2,
      })
        .bindPopup(
          `<strong>Vehicle: ${veh.callsign}</strong> (${veh.status})<br/>Cap: ${veh.max_capacity_units}<br/>Loc fresh: ${
            veh.is_location_fresh ? 'YES' : `STALE (${veh.location_age_hours}h)`
          }`
        )
        .addTo(group);
    }

    // 6. Supply requests
    for (const req of requests) {
      const color =
        req.urgency === 'critical'
          ? '#ef4444'
          : req.urgency === 'high'
          ? '#f97316'
          : '#eab308';
      const marker = L.circleMarker([req.lat, req.lng], {
        radius: 10,
        color: '#ffffff',
        fillColor: color,
        fillOpacity: 0.95,
        weight: 2,
      }).bindPopup(
        `<strong>Request (${req.urgency.toUpperCase()})</strong><br/>${req.quantity} ${req.unit_of_measure} ${
          req.item_name
        }<br/>${req.location_name} — Status: ${req.status}`
      );
      if (onSelectRequest) {
        marker.on('click', () => onSelectRequest(req));
      }
      marker.addTo(group);
    }
  }, [
    mapMode,
    segments,
    activeClosureMap,
    selectedProposal,
    activeAssignments,
    suppliers,
    vehicles,
    requests,
    onSelectRequest,
  ]);

  // SVG coordinate projection for Tactical Vector Fallback
  const proj = useMemo(() => {
    const lats = nodes.map((n) => n.lat).concat(requests.map((r) => r.lat));
    const lngs = nodes.map((n) => n.lng).concat(requests.map((r) => r.lng));
    const minLat = Math.min(...lats, 16.465) - 0.008;
    const maxLat = Math.max(...lats, 16.545) + 0.008;
    const minLng = Math.min(...lngs, 80.595) - 0.01;
    const maxLng = Math.max(...lngs, 80.71) + 0.01;
    const toXY = (lat: number, lng: number) => ({
      x: ((lng - minLng) / (maxLng - minLng)) * 760 + 20,
      y: (1 - (lat - minLat) / (maxLat - minLat)) * 340 + 20,
    });
    return { toXY };
  }, [nodes, requests]);

  return (
    <div className="map-card">
      <div className="map-toolbar">
        <div className="map-legend">
          <span className="legend-item">
            <span className="dot dot-req" /> Request
          </span>
          <span className="legend-item">
            <span className="dot dot-sup" /> Supplier
          </span>
          <span className="legend-item">
            <span className="dot dot-veh" /> Vehicle
          </span>
          <span className="legend-item">
            <span className="line-closed" /> Road Closed
          </span>
          <span className="legend-item">
            <span className="line-route" /> Proposed Route
          </span>
        </div>
        <div className="map-mode-switch">
          <button
            type="button"
            className={`btn-xs ${mapMode === 'leaflet' ? 'active' : ''}`}
            onClick={() => setMapMode('leaflet')}
          >
            <MapIcon size={13} /> OSM Map
          </button>
          <button
            type="button"
            className={`btn-xs ${mapMode === 'tactical' ? 'active' : ''}`}
            onClick={() => setMapMode('tactical')}
          >
            <Layers size={13} /> Tactical Grid (Offline)
          </button>
        </div>
      </div>

      {tileError && mapMode === 'leaflet' && (
        <div className="banner banner-warn">
          <AlertTriangle size={14} />
          <span>
            Map tile server unreachable — overlays remain visible or switch to{' '}
            <button type="button" className="link-btn" onClick={() => setMapMode('tactical')}>
              Tactical Grid (Offline)
            </button>
            .
          </span>
        </div>
      )}

      {mapMode === 'leaflet' ? (
        <div ref={mapElRef} className="leaflet-container-box" aria-label="Operational Map" />
      ) : (
        <svg viewBox="0 0 800 380" className="tactical-svg" role="img" aria-label="Tactical Grid Map">
          <rect x="0" y="0" width="800" height="380" fill="#0b1322" rx="8" />
          {/* Road Segments */}
          {segments.map((seg) => {
            const p1 = proj.toXY(seg.start_lat, seg.start_lng);
            const p2 = proj.toXY(seg.end_lat, seg.end_lng);
            const cl = activeClosureMap.get(seg.id);
            const isClosed = cl?.severity === 'closed';
            const isHazard = cl?.severity === 'hazardous';
            return (
              <g key={seg.id}>
                <line
                  x1={p1.x}
                  y1={p1.y}
                  x2={p2.x}
                  y2={p2.y}
                  stroke={isClosed ? '#ef4444' : isHazard ? '#f59e0b' : '#334155'}
                  strokeWidth={isClosed ? 4 : 2}
                  strokeDasharray={isClosed ? '7 5' : undefined}
                />
                {isClosed && (
                  <text
                    x={(p1.x + p2.x) / 2}
                    y={(p1.y + p2.y) / 2 - 6}
                    fill="#fca5a5"
                    fontSize="10"
                    textAnchor="middle"
                  >
                    CLOSED: {seg.name}
                  </text>
                )}
              </g>
            );
          })}

          {/* Selected proposal route */}
          {selectedProposal && selectedProposal.route_geometry.length > 1 && (
            <polyline
              fill="none"
              stroke="#22d3ee"
              strokeWidth="4"
              points={selectedProposal.route_geometry
                .map(([lat, lng]) => {
                  const pt = proj.toXY(lat, lng);
                  return `${pt.x},${pt.y}`;
                })
                .join(' ')}
            />
          )}

          {/* Suppliers */}
          {suppliers.map((sup) => {
            const pt = proj.toXY(sup.lat, sup.lng);
            return (
              <g key={sup.id}>
                <rect x={pt.x - 6} y={pt.y - 6} width="12" height="12" rx="2" fill="#38bdf8" stroke="#0f172a" />
                <text x={pt.x + 10} y={pt.y + 3} fill="#bae6fd" fontSize="10">
                  {sup.name.replace(' (SIMULATED)', '')}
                </text>
              </g>
            );
          })}

          {/* Vehicles */}
          {vehicles.map((veh) => {
            const pt = proj.toXY(veh.lat, veh.lng);
            return (
              <g key={veh.id}>
                <circle
                  cx={pt.x}
                  cy={pt.y}
                  r="6"
                  fill={veh.is_location_fresh ? '#34d399' : '#fbbf24'}
                  stroke="#0f172a"
                  strokeWidth="1.5"
                />
                <text x={pt.x} y={pt.y - 9} fill="#d1fae5" fontSize="9" textAnchor="middle">
                  {veh.callsign}
                </text>
              </g>
            );
          })}

          {/* Requests */}
          {requests.map((req) => {
            const pt = proj.toXY(req.lat, req.lng);
            return (
              <g
                key={req.id}
                style={{ cursor: 'pointer' }}
                onClick={() => onSelectRequest && onSelectRequest(req)}
              >
                <circle
                  cx={pt.x}
                  cy={pt.y}
                  r="8"
                  fill={req.urgency === 'critical' ? '#ef4444' : req.urgency === 'high' ? '#f97316' : '#eab308'}
                  stroke="#ffffff"
                  strokeWidth="2"
                />
                <text x={pt.x} y={pt.y + 18} fill="#f8fafc" fontSize="10" textAnchor="middle">
                  {req.location_name} ({req.urgency.toUpperCase()})
                </text>
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
}

