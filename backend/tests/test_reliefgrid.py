"""Comprehensive verification suite for ReliefGrid backend (unit, RBAC, idempotency, and 9 E2E scenarios)."""

from pathlib import Path
import sys
import tempfile
import unittest

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.main import app
from app.seed import initialize_and_seed


COORD = {"X-User-Id": "usr_coord"}
SUPPLIER = {"X-User-Id": "usr_supplier"}
FLEET = {"X-User-Id": "usr_fleet"}
NGO = {"X-User-Id": "usr_ngo"}
ADMIN = {"X-User-Id": "usr_admin"}


class ReliefGridBackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        settings.db_path = Path(self.tmpdir.name) / "test_reliefgrid.db"
        settings.simulate_weather_outage = False
        settings.simulate_routing_outage = False
        settings.simulate_malformed_agent = False
        settings.use_live_weather = False
        initialize_and_seed(force_reset=True)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_01_auth_required_and_personas(self) -> None:
        res = self.client.get("/api/v1/incidents")
        self.assertEqual(res.status_code, 401)
        personas = self.client.get("/api/v1/auth/personas")
        self.assertEqual(personas.status_code, 200)
        self.assertGreaterEqual(len(personas.json()), 5)

    def test_02_normal_flow_proposal_approve_and_delivery_lifecycle(self) -> None:
        # 1. Generate proposal for req_01 (1500L water -> Eastside 2500L -> TRUCK-ALPHA 3000)
        prop_res = self.client.post(
            "/api/v1/requests/req_01/proposals",
            headers={**COORD, "Idempotency-Key": "idem-prop-1"},
        )
        self.assertEqual(prop_res.status_code, 201, prop_res.text)
        prop = prop_res.json()
        self.assertEqual(prop["status"], "pending_review")
        self.assertEqual(prop["proposed_quantity"], 1500.0)
        self.assertFalse(prop["is_partial"])
        self.assertEqual(len(prop["agent_summary"]["agent_runs"]), 5)

        # Idempotent replay returns same proposal
        replay = self.client.post(
            "/api/v1/requests/req_01/proposals",
            headers={**COORD, "Idempotency-Key": "idem-prop-1"},
        )
        self.assertEqual(replay.status_code, 201)
        self.assertEqual(replay.json()["id"], prop["id"])

        # 2. Coordinator approves proposal
        dec = self.client.post(
            f"/api/v1/proposals/{prop['id']}/decision",
            json={"decision": "approve", "note": "Verified with depot"},
            headers={**COORD, "Idempotency-Key": "idem-dec-1"},
        )
        self.assertEqual(dec.status_code, 200, dec.text)
        asg = dec.json()["assignment"]
        self.assertEqual(asg["status"], "assigned")
        self.assertEqual(asg["approved_quantity"], 1500.0)

        # Duplicate approval without idempotency key fails with 409
        dup = self.client.post(
            f"/api/v1/proposals/{prop['id']}/decision",
            json={"decision": "approve"},
            headers=COORD,
        )
        self.assertEqual(dup.status_code, 409)

        # Stock reduced from 2500 -> 1000
        inv = [i for i in self.client.get("/api/v1/inventory", headers=COORD).json() if i["id"] == "inv_01"][0]
        self.assertEqual(inv["quantity_available"], 1000.0)

        # 3. Fleet moves delivery en_route -> completed
        ev1 = self.client.post(
            f"/api/v1/assignments/{asg['id']}/events",
            json={"status": "en_route", "note": "Departed Eastside yard"},
            headers=FLEET,
        )
        self.assertEqual(ev1.status_code, 201)
        self.assertEqual(ev1.json()["status"], "en_route")

        ev2 = self.client.post(
            f"/api/v1/assignments/{asg['id']}/events",
            json={"status": "completed", "note": "Signed off at shelter"},
            headers=FLEET,
        )
        self.assertEqual(ev2.status_code, 201)
        self.assertEqual(ev2.json()["status"], "completed")

        # Invalid transition after completed -> 409
        bad_ev = self.client.post(
            f"/api/v1/assignments/{asg['id']}/events",
            json={"status": "en_route"},
            headers=FLEET,
        )
        self.assertEqual(bad_ev.status_code, 409)

    def test_03_shortage_partial_proposal(self) -> None:
        # req_03 asks for 200 boxes food; Eastside only has 120
        res = self.client.post("/api/v1/requests/req_03/proposals", headers=COORD)
        self.assertEqual(res.status_code, 201)
        prop = res.json()
        self.assertTrue(prop["is_partial"])
        self.assertEqual(prop["proposed_quantity"], 120.0)
        self.assertEqual(prop["status"], "needs_review")
        self.assertTrue(any("Insufficient" in w for w in prop["warnings"]))

    def test_04_stale_inventory_flagged(self) -> None:
        # Request shelter tarps (inv_05 is unconfirmed & 14h stale)
        req = self.client.post(
            "/api/v1/incidents/inc_flood_01/requests",
            json={
                "item_id": "itm_tarp",
                "quantity": 20,
                "urgency": "high",
                "location_name": "South Delta Flood Shelter",
                "lat": 16.4720,
                "lng": 80.6580,
            },
            headers=NGO,
        )
        self.assertEqual(req.status_code, 201)
        prop = self.client.post(
            f"/api/v1/requests/{req.json()['id']}/proposals",
            headers=COORD,
        ).json()
        self.assertEqual(prop["status"], "needs_review")
        self.assertTrue(any("STALE" in w for w in prop["warnings"]))

    def test_05_road_closure_detour_and_full_blockage(self) -> None:
        # Generate proposal for req_02 (Northridge -> Kaveri Ward Clinic)
        # Close Market/Riverfront bridge & Industrial Link Road to force detour
        cl = self.client.post(
            "/api/v1/incidents/inc_flood_01/closures",
            json={
                "segment_id": "seg_east_clinic",
                "road_name": "Industrial Link Road",
                "condition_type": "flooded",
                "severity": "closed",
                "reason": "Submerged underpass",
                "source": "Field Scout",
                "start_lat": 16.5100,
                "start_lng": 80.6880,
                "end_lat": 16.4890,
                "end_lng": 80.6820,
            },
            headers=COORD,
        )
        self.assertEqual(cl.status_code, 201)

        prop = self.client.post("/api/v1/requests/req_02/proposals", headers=COORD).json()
        self.assertIsNotNone(prop["route_distance_km"])
        # Now also close Highland Spur and Civic Hospital Road and Eastern Embankment Rd to block Kaveri Clinic completely
        for seg_id, name in [
            ("seg_se_clinic", "Highland Spur"),
            ("seg_central_clinic", "Civic Hospital Road"),
            ("seg_clinic_shelter", "Eastern Embankment Rd"),
        ]:
            self.client.post(
                "/api/v1/incidents/inc_flood_01/closures",
                json={
                    "segment_id": seg_id,
                    "road_name": name,
                    "condition_type": "flooded",
                    "severity": "closed",
                    "reason": "Impassable floodwater",
                    "source": "Field Scout",
                    "start_lat": 16.49,
                    "start_lng": 80.68,
                    "end_lat": 16.49,
                    "end_lng": 80.68,
                },
                headers=COORD,
            )

        blocked_prop = self.client.post("/api/v1/requests/req_02/proposals", headers=COORD).json()
        self.assertEqual(blocked_prop["status"], "needs_review")
        self.assertEqual(blocked_prop["route_reference"], "NO_UNBLOCKED_ROUTE")

    def test_06_stale_vehicle_flagged(self) -> None:
        # Mark fresh vehicles unavailable so only stale veh_03 remains
        for vid in ("veh_01", "veh_02"):
            self.client.patch(f"/api/v1/vehicles/{vid}", json={"status": "unavailable"}, headers=FLEET)
        prop = self.client.post("/api/v1/requests/req_01/proposals", headers=COORD).json()
        self.assertEqual(prop["status"], "needs_review")
        self.assertTrue(any("STALE" in w and "TRUCK-CHARLIE" in w for w in prop["warnings"]))

    def test_07_provider_outages_produce_safe_degraded_state(self) -> None:
        self.client.post(
            "/api/v1/admin/simulation-flags",
            json={"simulate_weather_outage": True, "simulate_routing_outage": True},
            headers=COORD,
        )
        prop = self.client.post("/api/v1/requests/req_01/proposals", headers=COORD).json()
        self.assertEqual(prop["status"], "needs_review")
        self.assertEqual(prop["route_reference"], "ROUTING_PROVIDER_UNAVAILABLE")
        self.assertTrue(any("Weather provider unreachable" in w for w in prop["warnings"]))

    def test_08_malformed_agent_output_caught_by_schema_guard(self) -> None:
        self.client.post(
            "/api/v1/admin/simulation-flags",
            json={"simulate_malformed_agent": True},
            headers=COORD,
        )
        prop = self.client.post("/api/v1/requests/req_01/proposals", headers=COORD).json()
        self.assertEqual(prop["status"], "needs_review")
        self.assertIsNone(prop["vehicle_id"])
        runs = prop["agent_summary"]["agent_runs"]
        alloc_run = [r for r in runs if r["agent_name"] == "Allocation Agent"][0]
        self.assertEqual(alloc_run["status"], "failed")

    def test_09_rbac_blocks_non_coordinator_approval_and_edit_approve_audits(self) -> None:
        prop = self.client.post("/api/v1/requests/req_01/proposals", headers=COORD).json()

        # Non-coordinators must be denied 403
        for headers in (FLEET, SUPPLIER, NGO):
            denied = self.client.post(
                f"/api/v1/proposals/{prop['id']}/decision",
                json={"decision": "approve"},
                headers=headers,
            )
            self.assertEqual(denied.status_code, 403)

        # Coordinator edits quantity & approves
        edited = self.client.post(
            f"/api/v1/proposals/{prop['id']}/decision",
            json={
                "decision": "edit_approve",
                "edited_quantity": 1000,
                "note": "Split shipment to preserve reserve",
            },
            headers=COORD,
        )
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.json()["assignment"]["approved_quantity"], 1000.0)
        self.assertTrue(edited.json()["proposal"]["is_partial"])

        audit = self.client.get("/api/v1/audit", headers=COORD).json()
        actions = [a["action"] for a in audit]
        self.assertIn("proposal_edited_and_approved", actions)


if __name__ == "__main__":
    unittest.main(verbosity=2)

