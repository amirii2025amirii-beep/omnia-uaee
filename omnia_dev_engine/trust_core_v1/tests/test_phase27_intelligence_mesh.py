from __future__ import annotations

import unittest

from omnia_dev_engine.trust_core_v1.intelligence_mesh import (
    MeshNodeSpec,
    SelfHostedIntelligenceMesh,
)


class Phase27SelfHostedIntelligenceMeshTests(unittest.TestCase):
    def test_node_registration_health_check_and_local_preference_selection(self) -> None:
        ts = "2026-12-09T21:55:00Z"
        mesh = SelfHostedIntelligenceMesh()

        mesh.register_node(MeshNodeSpec("loc-1", "LOCAL_NODE", "http://127.0.0.1:8081", ("AUDIT_SCAN", "RAG"), ts))
        mesh.register_node(MeshNodeSpec("cld-1", "CLOUD_NODE", "https://mesh.example.internal", ("AUDIT_SCAN",), ts))

        # Before health checks, health_state defaults to UNKNOWN and selection is blocked.
        initial_sel = mesh.select_node("AUDIT_SCAN", prefer_local=True)
        self.assertFalse(initial_sel["selected"])
        self.assertFalse(initial_sel["verified"])

        mesh.record_health_check("loc-1", "HEALTHY", ts, latency_ms=12.0)
        mesh.record_health_check("cld-1", "HEALTHY", ts, latency_ms=45.0)

        local_sel = mesh.select_node("AUDIT_SCAN", prefer_local=True)
        self.assertTrue(local_sel["selected"])
        self.assertEqual(local_sel["node_id"], "loc-1")
        self.assertFalse(local_sel["verified"])

        # Marking local node OFFLINE fails over cleanly to cloud node.
        mesh.record_health_check("loc-1", "OFFLINE", "2026-12-09T21:56:00Z")
        fallback_sel = mesh.select_node("AUDIT_SCAN", prefer_local=True)
        self.assertTrue(fallback_sel["selected"])
        self.assertEqual(fallback_sel["node_id"], "cld-1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
