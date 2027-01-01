"""Tests for cognitive_design_evolution_v1 — the designer learns from itself."""

import dataclasses
import hashlib
import json
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from omnia_dev_engine.cognitive.capability_discovery_v1 import (
    CapabilityDiscoveryV1,
)
from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    DESIGN_OUTCOME_APPLIED_FAILED,
    DESIGN_OUTCOME_APPLIED_OK,
    LoopDesign,
    PersistentDesignLedger,
)
from omnia_dev_engine.cognitive.cognitive_autoloop_v1 import (
    CognitiveAutoLoopV1,
)
from omnia_dev_engine.cognitive.cognitive_design_evolution_v1 import (
    DESIGN_EVOLUTION_VERSION,
    CognitiveDesignEvolutionV1,
    DesignPolicy,
    EvolutionError,
    verify_policy,
)


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


_HELPER_ALPHA = textwrap.dedent(
    """
    def zero_one():
        return 1

    def add_one(x):
        return x + 1

    def answer():
        return 42

    def boom():
        raise RuntimeError("boom-capability")
    """
).lstrip()

_HELPER_MODULE = "omnia_evolution_support_alpha"


def _make_registry(entries):
    caps = []
    for module, qualname, kind in entries:
        caps.append({
            "capability_id": f"{module}:{qualname}",
            "module": module,
            "qualname": qualname,
            "kind": kind,
            "docstring": "",
            "module_sha256": "0" * 64,
        })
    reg = {
        "discovery_version": "capability_discovery_v1",
        "packages_scanned": [],
        "modules_scanned": len(entries),
        "module_records": [],
        "capabilities": caps,
    }
    reg["registry_sha256"] = hashlib.sha256(_canonical(reg)).hexdigest()
    return reg


class EvolutionSupport(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        helpers_dir = Path(self._tmp.name) / "helpers"
        helpers_dir.mkdir()
        (helpers_dir / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8"
        )
        self._helpers_dir = helpers_dir
        self._sys_path_added = str(helpers_dir) not in sys.path
        if self._sys_path_added:
            sys.path.insert(0, str(helpers_dir))

        self.registry = _make_registry([
            (_HELPER_MODULE, "zero_one", "function"),
            (_HELPER_MODULE, "add_one", "function"),
            (_HELPER_MODULE, "answer", "function"),
            (_HELPER_MODULE, "boom", "function"),
        ])
        self.evolver = CognitiveDesignEvolutionV1(helpers_dir)
        self.autoloop = CognitiveAutoLoopV1(helpers_dir)
        self.ledger_dir = tempfile.mkdtemp(prefix="evolution-ledger-")

        root_tmp = tempfile.mkdtemp(prefix="evolution-root-")
        self.allowed_root = root_tmp
        self.workspace = str(Path(root_tmp) / "ws")
        Path(self.workspace).mkdir()

    def tearDown(self):
        if self._sys_path_added:
            sys.path.remove(str(self._helpers_dir))
        self._tmp.cleanup()

    def _dledger(self, name="design.db"):
        return PersistentDesignLedger(Path(self.ledger_dir) / name)

    def _gledger(self, name="genesis.db"):
        from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
            PersistentGenesisLedger,
        )
        return PersistentGenesisLedger(Path(self.ledger_dir) / name)

    def _design(self, dledger, genesis_id, caps, outcome, nonce="0"):
        design = LoopDesign(
            genesis_id=genesis_id,
            objective="seeded:" + nonce,
            bindings=tuple(
                {"capability_id": c, "role": f"stage-{i}"}
                for i, c in enumerate(caps, start=1)
            ),
            rationale="seeded",
            ledger_sha256=hashlib.sha256(nonce.encode()).hexdigest(),
            registry_sha256=self.registry["registry_sha256"],
        )
        dledger.record(design, outcome=outcome)
        return design


class ConstructionTests(EvolutionSupport):

    def test_version_tag(self):
        self.assertEqual(
            DESIGN_EVOLUTION_VERSION, "cognitive_design_evolution_v1"
        )

    def test_rejects_missing_repo_root(self):
        with self.assertRaises(EvolutionError) as ctx:
            CognitiveDesignEvolutionV1(
                self._helpers_dir / "no" / "such"
            )
        self.assertIn("REPO_ROOT_MISSING", str(ctx.exception))


class EvolveTests(EvolutionSupport):

    def test_empty_ledger_yields_neutral_policy(self):
        policy = self.evolver.evolve(design_ledger=self._dledger())
        self.assertEqual(policy.banned, ())
        self.assertEqual(policy.preferred, ())
        self.assertEqual(policy.stats, ())
        self.assertEqual(len(policy.policy_sha256), 64)
        self.assertTrue(verify_policy(policy))

    def test_failed_design_bans_capabilities(self):
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:boom"],
                     DESIGN_OUTCOME_APPLIED_FAILED, "a")
        self._design(dledger, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "b")
        policy = self.evolver.evolve(design_ledger=dledger)
        self.assertEqual(policy.banned, (f"{_HELPER_MODULE}:boom",))
        self.assertEqual(policy.preferred, (f"{_HELPER_MODULE}:answer",))

    def test_mixed_record_is_not_banned_and_still_boosted(self):
        # One success outweighs one failure for the ban rule (only
        # ALL-FAILED capabilities are banned), but the success still
        # boosts the capability into 'preferred'.
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:add_one"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        self._design(dledger, "e", [f"{_HELPER_MODULE}:add_one"],
                     DESIGN_OUTCOME_APPLIED_FAILED, "b")
        policy = self.evolver.evolve(design_ledger=dledger)
        cid = f"{_HELPER_MODULE}:add_one"
        self.assertNotIn(cid, policy.banned)
        self.assertEqual(policy.preferred, (cid,))
        self.assertEqual(policy.stats, ((cid, 2, 1, 1),))

    def test_preferred_ranked_by_successes(self):
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:zero_one"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        self._design(dledger, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "b")
        self._design(dledger, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "c")
        policy = self.evolver.evolve(design_ledger=dledger)
        self.assertEqual(
            policy.preferred,
            (f"{_HELPER_MODULE}:answer", f"{_HELPER_MODULE}:zero_one"),
        )

    def test_genesis_filter_scopes_the_policy(self):
        dledger = self._dledger()
        self._design(dledger, "alpha", [f"{_HELPER_MODULE}:boom"],
                     DESIGN_OUTCOME_APPLIED_FAILED, "a")
        self._design(dledger, "beta", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "b")
        scoped = self.evolver.evolve(
            design_ledger=dledger, genesis_id="alpha")
        self.assertEqual(scoped.banned, (f"{_HELPER_MODULE}:boom",))
        self.assertEqual(scoped.preferred, ())
        self.assertEqual(scoped.genesis_id, "alpha")
        full = self.evolver.evolve(design_ledger=dledger)
        self.assertEqual(full.banned, (f"{_HELPER_MODULE}:boom",))
        self.assertEqual(full.preferred, (f"{_HELPER_MODULE}:answer",))

    def test_invalid_ledger_and_genesis_id(self):
        for bad in (None, "ledger", 5):
            with self.assertRaises(EvolutionError) as ctx:
                self.evolver.evolve(design_ledger=bad)
            self.assertIn("INVALID_LEDGER", str(ctx.exception))
        for bad in ("", 5, True):
            with self.assertRaises(EvolutionError) as ctx:
                self.evolver.evolve(
                    design_ledger=self._dledger(), genesis_id=bad)
            self.assertIn("INVALID_GENESIS_ID", str(ctx.exception))

    def test_policy_deterministic_and_adapts_with_new_outcomes(self):
        dledger = self._dledger()
        p1 = self.evolver.evolve(design_ledger=dledger)
        p2 = self.evolver.evolve(design_ledger=dledger)
        self.assertEqual(p1.policy_sha256, p2.policy_sha256)
        self._design(dledger, "e", [f"{_HELPER_MODULE}:boom"],
                     DESIGN_OUTCOME_APPLIED_FAILED, "a")
        p3 = self.evolver.evolve(design_ledger=dledger)
        self.assertNotEqual(p1.policy_sha256, p3.policy_sha256)
        self.assertEqual(p3.banned, (f"{_HELPER_MODULE}:boom",))
        self.assertNotEqual(p1.ledger_sha256, p3.ledger_sha256)

    def test_ledger_sha_tracks_history_content(self):
        d1 = self._dledger("a.db")
        self._design(d1, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        d2 = self._dledger("b.db")
        self._design(d2, "e", [f"{_HELPER_MODULE}:zero_one"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        p1 = self.evolver.evolve(design_ledger=d1)
        p2 = self.evolver.evolve(design_ledger=d2)
        self.assertNotEqual(p1.ledger_sha256, p2.ledger_sha256)
        d1.close()
        d2.close()


class PolicyTests(EvolutionSupport):

    def test_policy_is_frozen(self):
        policy = self.evolver.evolve(design_ledger=self._dledger())
        with self.assertRaises(dataclasses.FrozenInstanceError):
            policy.banned = ("x",)  # type: ignore[misc]

    def test_tampered_policy_detected_fail_closed(self):
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        policy = self.evolver.evolve(design_ledger=dledger)
        self.assertTrue(verify_policy(policy))
        object.__setattr__(policy, "banned", ("x",))
        self.assertFalse(verify_policy(policy))
        with self.assertRaises(EvolutionError) as ctx:
            self.evolver.restrict_pool(policy, ["anything"])
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))

    def test_restrict_pool_removes_banned_and_dedups(self):
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:boom"],
                     DESIGN_OUTCOME_APPLIED_FAILED, "a")
        policy = self.evolver.evolve(design_ledger=dledger)
        pool = self.evolver.restrict_pool(policy, [
            f"{_HELPER_MODULE}:answer",
            f"{_HELPER_MODULE}:boom",
            f"{_HELPER_MODULE}:answer",
            f"{_HELPER_MODULE}:boom",
            f"{_HELPER_MODULE}:zero_one",
        ])
        self.assertEqual(pool, [
            f"{_HELPER_MODULE}:answer",
            f"{_HELPER_MODULE}:zero_one",
        ])

    def test_restrict_pool_orders_preferred_first(self):
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:zero_one"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        self._design(dledger, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "b")
        policy = self.evolver.evolve(design_ledger=dledger)
        pool = self.evolver.restrict_pool(policy, [
            f"{_HELPER_MODULE}:add_one",
            f"{_HELPER_MODULE}:zero_one",
            f"{_HELPER_MODULE}:answer",
        ])
        self.assertEqual(pool, [
            f"{_HELPER_MODULE}:answer",
            f"{_HELPER_MODULE}:zero_one",
            f"{_HELPER_MODULE}:add_one",
        ])

    def test_restrict_pool_input_order_independent(self):
        dledger = self._dledger()
        self._design(dledger, "e", [f"{_HELPER_MODULE}:answer"],
                     DESIGN_OUTCOME_APPLIED_OK, "a")
        policy = self.evolver.evolve(design_ledger=dledger)
        ids = [f"{_HELPER_MODULE}:{n}"
               for n in ("add_one", "zero_one", "answer", "boom")]
        forward = self.evolver.restrict_pool(policy, ids)
        backward = self.evolver.restrict_pool(policy, list(reversed(ids)))
        self.assertEqual(forward, backward)
        self.assertEqual(forward[0], f"{_HELPER_MODULE}:answer")

    def test_restrict_pool_validation_errors(self):
        policy = self.evolver.evolve(design_ledger=self._dledger())
        for bad in (None, "policy", 5, LoopDesign):
            with self.assertRaises(EvolutionError) as ctx:
                self.evolver.restrict_pool(bad, ["a"])
            self.assertIn("INVALID_POLICY", str(ctx.exception))
        for bad in (None, "answer", 5, [""], [5], [None]):
            with self.assertRaises(EvolutionError) as ctx:
                self.evolver.restrict_pool(policy, bad)
            self.assertIn("INVALID_POOL", str(ctx.exception))


class MetaMetaWiredTests(EvolutionSupport):

    def test_meta_meta_loop_policy_closes_over_real_outcomes(self):
        gledger = self._gledger()
        dledger = self._dledger()
        # Round 1: the loop runs on the full pool; 'boom' fails (data).
        report1 = self.autoloop.run(
            genesis_id="evo",
            genesis_ledger=gledger,
            design_ledger=dledger,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=3,
            registry=self.registry,
        )
        self.assertEqual(
            report1["outcomes"],
            ["VERIFIED_EXECUTED_OK", "VERIFIED_EXEC_FAILED",
             "VERIFIED_EXECUTED_OK"],
        )
        # The rule evolves from the real recorded outcomes.
        policy = self.evolver.evolve(design_ledger=dledger)
        self.assertIn(f"{_HELPER_MODULE}:boom", policy.banned)
        pool = self.evolver.restrict_pool(policy, [
            f"{_HELPER_MODULE}:answer",
            f"{_HELPER_MODULE}:add_one",
            f"{_HELPER_MODULE}:boom",
            f"{_HELPER_MODULE}:zero_one",
        ])
        self.assertNotIn(f"{_HELPER_MODULE}:boom", pool)
        # Round 2: the evolved rule drives the designer — no failures.
        report2 = self.autoloop.run(
            genesis_id="evo",
            genesis_ledger=gledger,
            design_ledger=dledger,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=2,
            registry=self.registry,
            candidate_pool=pool,
        )
        self.assertEqual(
            report2["outcomes"], ["VERIFIED_EXECUTED_OK"] * 2)
        self.assertTrue(report2["all_executed_ok"])
        for cr in report2["cycle_reports"]:
            self.assertNotIn(
                f"{_HELPER_MODULE}:boom", cr["designed_bindings"])
        # The rule keeps adapting: new outcomes -> new policy sha.
        policy2 = self.evolver.evolve(design_ledger=dledger)
        self.assertNotEqual(
            policy2.policy_sha256, policy.policy_sha256)
        self.assertNotIn(
            f"{_HELPER_MODULE}:boom", policy2.preferred)
        gledger.close()
        dledger.close()

    def test_real_discovery_registry_end_to_end(self):
        # The policy is computed over a REAL section-5 registry and the
        # restricted pool stays inside the discovered world.
        repo = Path(tempfile.mkdtemp(prefix="evolution-repo-"))
        pkg = repo / "helpers"
        pkg.mkdir()
        (pkg / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8")
        sys.path.insert(0, str(repo))
        self.addCleanup(sys.path.remove, str(repo))
        reg = CapabilityDiscoveryV1(repo, packages=("helpers",)).discover()
        self.assertGreater(len(reg["capabilities"]), 0)
        dledger = self._dledger("real.db")
        self._design(
            dledger, "real", [f"helpers.{_HELPER_MODULE}:boom"],
            DESIGN_OUTCOME_APPLIED_FAILED, "a")
        evolver = CognitiveDesignEvolutionV1(repo)
        policy = evolver.evolve(design_ledger=dledger)
        self.assertEqual(
            policy.banned, (f"helpers.{_HELPER_MODULE}:boom",))
        pool_ids = [c["capability_id"] for c in reg["capabilities"]]
        pool = evolver.restrict_pool(policy, pool_ids)
        self.assertNotIn(f"helpers.{_HELPER_MODULE}:boom", pool)
        self.assertLess(len(pool), len(pool_ids))
        dledger.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
