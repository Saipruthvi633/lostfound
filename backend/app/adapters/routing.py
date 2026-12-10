"""Road-network routing adapter with closure avoidance, detour detection, and degraded fallback."""

from dataclasses import dataclass
import heapq
import math
from typing import Any

from app.config import settings
from app.db import utc_now_iso


@dataclass(frozen=True)
class RoadNode:
    id: str
    name: str
    lat: float
    lng: float


@dataclass(frozen=True)
class RoadSegment:
    id: str
    name: str
    from_node: str
    to_node: str
    distance_km: float
    speed_kph: float


# Bounded demo road network for Riverbend Valley Flood Zone
DEMO_NODES: dict[str, RoadNode] = {
    "n_hub_west": RoadNode("n_hub_west", "Westgate Logistics Hub", 16.5180, 80.6050),
    "n_depot_north": RoadNode("n_depot_north", "Northridge Medical Depot", 16.5350, 80.6420),
    "n_bridge_north": RoadNode("n_bridge_north", "Riverfront North Crossing", 16.5200, 80.6400),
    "n_central": RoadNode("n_central", "Central Command Junction", 16.5062, 80.6480),
    "n_east_depot": RoadNode("n_east_depot", "Eastside Relief Warehouse", 16.5100, 80.6880),
    "n_ring_ne": RoadNode("n_ring_ne", "Outer Ring NE Bypass", 16.5380, 80.6780),
    "n_river_south": RoadNode("n_river_south", "Lowlands Ferry Crossing", 16.4860, 80.6350),
    "n_shelter_south": RoadNode("n_shelter_south", "South Delta Flood Shelter", 16.4720, 80.6580),
    "n_clinic_east": RoadNode("n_clinic_east", "Kaveri Ward Clinic", 16.4890, 80.6820),
    "n_ring_se": RoadNode("n_ring_se", "Highland Bypass South", 16.4950, 80.7020),
}

DEMO_SEGMENTS: list[RoadSegment] = [
    RoadSegment("seg_west_bridge", "Canal Road West", "n_hub_west", "n_bridge_north", 4.1, 35.0),
    RoadSegment("seg_west_south", "Old Mill Bypass", "n_hub_west", "n_river_south", 5.4, 38.0),
    RoadSegment("seg_north_bridge", "Northridge Avenue", "n_depot_north", "n_bridge_north", 2.1, 35.0),
    RoadSegment("seg_north_ring", "Hillcrest Ring Road", "n_depot_north", "n_ring_ne", 4.5, 48.0),
    RoadSegment("seg_bridge_central", "Riverfront Main Bridge", "n_bridge_north", "n_central", 2.2, 32.0),
    RoadSegment("seg_central_east", "Station Trunk Road", "n_central", "n_east_depot", 4.7, 40.0),
    RoadSegment("seg_ring_east", "Outer Ring NE Connector", "n_ring_ne", "n_east_depot", 3.9, 50.0),
    RoadSegment("seg_central_south", "Market Floodway Road", "n_central", "n_river_south", 2.9, 28.0),
    RoadSegment("seg_south_shelter", "Delta Causeway", "n_river_south", "n_shelter_south", 3.3, 25.0),
    RoadSegment("seg_central_clinic", "Civic Hospital Road", "n_central", "n_clinic_east", 4.5, 36.0),
    RoadSegment("seg_east_clinic", "Industrial Link Road", "n_east_depot", "n_clinic_east", 2.8, 40.0),
    RoadSegment("seg_east_se", "Highland Expressway N", "n_east_depot", "n_ring_se", 2.6, 52.0),
    RoadSegment("seg_se_clinic", "Highland Spur", "n_ring_se", "n_clinic_east", 2.4, 46.0),
    RoadSegment("seg_clinic_shelter", "Eastern Embankment Rd", "n_clinic_east", "n_shelter_south", 3.6, 34.0),
    RoadSegment("seg_west_north", "West Perimeter Hwy", "n_hub_west", "n_depot_north", 4.9, 45.0),
]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in km (used only for node snapping, never misrepresented as road route)."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _nearest_node(lat: float, lng: float) -> RoadNode:
    return min(DEMO_NODES.values(), key=lambda n: haversine_km(lat, lng, n.lat, n.lng))


def _is_segment_blocked(seg: RoadSegment, active_closures: list[dict[str, Any]]) -> dict[str, Any] | None:
    n1 = DEMO_NODES[seg.from_node]
    n2 = DEMO_NODES[seg.to_node]
    mid_lat = (n1.lat + n2.lat) / 2.0
    mid_lng = (n1.lng + n2.lng) / 2.0

    for cl in active_closures:
        if cl.get("status") != "active" or cl.get("severity") != "closed":
            continue
        if cl.get("segment_id") == seg.id:
            return cl
        cl_mid_lat = (float(cl["start_lat"]) + float(cl["end_lat"])) / 2.0
        cl_mid_lng = (float(cl["start_lng"]) + float(cl["end_lng"])) / 2.0
        if haversine_km(mid_lat, mid_lng, cl_mid_lat, cl_mid_lng) <= 0.45:
            return cl
    return None


def _dijkstra(
    start_id: str,
    end_id: str,
    blocked_ids: set[str],
    hazard_ids: set[str],
) -> tuple[list[RoadSegment], float, float] | None:
    adj: dict[str, list[tuple[str, RoadSegment]]] = {nid: [] for nid in DEMO_NODES}
    for seg in DEMO_SEGMENTS:
        if seg.id in blocked_ids:
            continue
        adj[seg.from_node].append((seg.to_node, seg))
        adj[seg.to_node].append((seg.from_node, seg))

    pq: list[tuple[float, str]] = [(0.0, start_id)]
    dist_min: dict[str, float] = {start_id: 0.0}
    prev: dict[str, tuple[str, RoadSegment]] = {}

    while pq:
        cost, u = heapq.heappop(pq)
        if u == end_id:
            break
        if cost > dist_min.get(u, float("inf")):
            continue
        for v, seg in adj[u]:
            # Penalize hazardous (not closed) segments slightly so safer routes are preferred
            travel_min = (seg.distance_km / seg.speed_kph) * 60.0
            penalty = 1.35 if seg.id in hazard_ids else 1.0
            nxt = cost + travel_min * penalty
            if nxt < dist_min.get(v, float("inf")):
                dist_min[v] = nxt
                prev[v] = (u, seg)
                heapq.heappush(pq, (nxt, v))

    if end_id not in prev and start_id != end_id:
        return None

    segs: list[RoadSegment] = []
    cur = end_id
    while cur != start_id:
        p_node, seg = prev[cur]
        segs.append(seg)
        cur = p_node
    segs.reverse()

    total_km = round(sum(s.distance_km for s in segs), 2)
    total_min = round(sum((s.distance_km / s.speed_kph) * 60.0 for s in segs), 1)
    return segs, total_km, total_min


def _build_geometry(
    start_node: RoadNode,
    end_node: RoadNode,
    segs: list[RoadSegment],
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
) -> list[list[float]]:
    coords: list[list[float]] = [[round(origin_lat, 5), round(origin_lng, 5)]]
    cur = start_node.id
    coords.append([start_node.lat, start_node.lng])
    for seg in segs:
        nxt = seg.to_node if seg.from_node == cur else seg.from_node
        node = DEMO_NODES[nxt]
        coords.append([node.lat, node.lng])
        cur = nxt
    coords.append([round(dest_lat, 5), round(dest_lng, 5)])
    return coords


def compute_route(
    origin_lat: float,
    origin_lng: float,
    dest_lat: float,
    dest_lng: float,
    active_closures: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute a closure-aware route over the demo road graph with transparent warnings."""
    now = utc_now_iso()

    if settings.simulate_routing_outage:
        return {
            "status": "degraded",
            "route_available": False,
            "route_reference": "ROUTING_PROVIDER_UNAVAILABLE",
            "route_source": "Routing Adapter (UNAVAILABLE)",
            "distance_km": None,
            "eta_minutes": None,
            "geometry": [],
            "segment_ids": [],
            "segment_names": [],
            "avoided_closures": [],
            "hazardous_segments": [],
            "retrieved_at": now,
            "warnings": [
                "Routing provider is currently unreachable (simulated outage).",
                "Cannot confirm road route or closure avoidance; coordinator manual review required.",
            ],
        }

    start_node = _nearest_node(origin_lat, origin_lng)
    end_node = _nearest_node(dest_lat, dest_lng)

    blocked_map: dict[str, dict[str, Any]] = {}
    hazard_map: dict[str, dict[str, Any]] = {}
    for seg in DEMO_SEGMENTS:
        cl = _is_segment_blocked(seg, active_closures)
        if cl:
            blocked_map[seg.id] = cl
            continue
        for item in active_closures:
            if item.get("status") == "active" and item.get("severity") == "hazardous":
                if item.get("segment_id") == seg.id:
                    hazard_map[seg.id] = item

    baseline = _dijkstra(start_node.id, end_node.id, set(), set())
    safe_result = _dijkstra(start_node.id, end_node.id, set(blocked_map.keys()), set(hazard_map.keys()))

    if safe_result is None:
        return {
            "status": "blocked",
            "route_available": False,
            "route_reference": "NO_UNBLOCKED_ROUTE",
            "route_source": "ReliefGrid Demo Road Graph (Local)",
            "distance_km": None,
            "eta_minutes": None,
            "geometry": [],
            "segment_ids": [],
            "segment_names": [],
            "avoided_closures": [
                f"{cl['road_name']} ({cl['condition_type']})" for cl in blocked_map.values()
            ],
            "hazardous_segments": [],
            "retrieved_at": now,
            "warnings": [
                "All known road graph paths between supplier and destination are blocked by active closures.",
                "Manual intervention, boat/air support, or closure verification required before dispatch.",
            ],
        }

    segs, total_km, total_min = safe_result
    connector_km = round(
        haversine_km(origin_lat, origin_lng, start_node.lat, start_node.lng)
        + haversine_km(end_node.lat, end_node.lng, dest_lat, dest_lng),
        2,
    )
    total_km = round(total_km + connector_km, 2)
    total_min = round(total_min + (connector_km / 25.0) * 60.0, 1)

    avoided = []
    if baseline is not None:
        base_segs, base_km, base_min = baseline
        for bseg in base_segs:
            if bseg.id in blocked_map:
                cl = blocked_map[bseg.id]
                avoided.append(f"{cl['road_name']} ({cl['reason']})")

    hazards = [
        f"{s.name}: {hazard_map[s.id]['reason']}"
        for s in segs
        if s.id in hazard_map
    ]

    warnings = [
        "Route avoids recorded active closures in the demo graph, but physical road safety is NOT guaranteed."
    ]
    if avoided:
        warnings.append(
            f"Detour active: avoided closed road(s) [{'; '.join(avoided)}]."
        )
    if hazards:
        warnings.append(
            f"Route traverses hazardous segment(s): [{'; '.join(hazards)}]. Proceed with caution."
        )

    geometry = _build_geometry(
        start_node, end_node, segs, origin_lat, origin_lng, dest_lat, dest_lng
    )
    seg_ids = [s.id for s in segs]
    seg_names = [s.name for s in segs]
    route_ref = " -> ".join([start_node.name] + seg_names + [end_node.name]) if seg_names else f"{start_node.name} local"

    return {
        "status": "ok",
        "route_available": True,
        "route_reference": route_ref,
        "route_source": "ReliefGrid Demo Road Graph (Closure-Aware)",
        "distance_km": total_km,
        "eta_minutes": total_min,
        "geometry": geometry,
        "segment_ids": seg_ids,
        "segment_names": seg_names,
        "avoided_closures": avoided,
        "hazardous_segments": hazards,
        "retrieved_at": now,
        "warnings": warnings,
    }
