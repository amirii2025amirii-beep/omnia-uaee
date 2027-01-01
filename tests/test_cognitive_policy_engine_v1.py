"""Tests for cognitive_policy_engine_v1 — the rule becomes a portable,
shareable, self-tuning artifact (memory + federation + self-tuning)."""

import dataclasses
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.cognitive.cognitive_design_evolution_v1 import (
    DESIGN_EVOLUTION_VERSION,
    CognitiveDesignEvolutionV1,
    DesignPolicy,
    verify_policy,
)
from omnia_dev_engine.cognitive.cognitive_policy_engine_v1 import (
    POLICY_ENGINE_VERSION,
    CognitivePolicyEngineV1,
    PolicyEngineError,
    TunedStrategy,
)
from omnia_dev_engine.cognitive.cognitive_evolved_autoloop_v1 import (
    CognitiveEvolvedAutoLoopV1,
)
from omnia_dev_engine.cognitive.cognitive_loop_designer_v1 import (
    DESIGN_OUTCOME_APPLIED_FAILED,
    DESIGN_OUTCOME_APPLIED_OK,
    LoopDesign,
    PersistentDesignLedger,
)


def _canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


_HELPER_ALPHA = (
    "def zero_one():\n"
    "    return 1\n"
    "\n"
    "def add_one(x):\n"
    "    return x + 1\n"
    "\n"
    "def answer():\n"
    "    return 42\n"
    "\n"
    "def boom():\n"
    "    raise RuntimeError(\"boom-capability\")\n"
)

_HELPER_MODULE = "omnia_policy_engine_support_alpha"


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


class PolicyEngineSupport(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        helpers_dir = Path(self._tmp.name) / "helpers"
        helpers_dir.mkdir()
        (helpers_dir / f"{_HELPER_MODULE}.py").write_text(
            _HELPER_ALPHA, encoding="utf-8"
        )
        self._helpers_dir = helpers_dir
        self.engine = CognitivePolicyEngineV1(helpers_dir)
        self.evolver = CognitiveDesignEvolutionV1(helpers_dir)
        self.evolved = CognitiveEvolvedAutoLoopV1(helpers_dir)
        self.mem_dir = Path(self._tmp.name) / "memory"
        self.ledger_dir = Path(self._tmp.name) / "ledgers"
        self.ledger_dir.mkdir()

        root_tmp = Path(self._tmp.name) / "root"
        (root_tmp / "ws").mkdir(parents=True)
        self.allowed_root = str(root_tmp)
        self.workspace = str(root_tmp / "ws")

    def tearDown(self):
        self._tmp.cleanup()

    def _policy(self, genesis="g", rows=(), banned=(), preferred=(),
                nonce="n"):
        return DesignPolicy(
            policy_version=DESIGN_EVOLUTION_VERSION,
            genesis_id=genesis,
            banned=tuple(banned),
            preferred=tuple(preferred),
            stats=tuple(tuple(row) for row in rows),
            ledger_sha256=hashlib.sha256(nonce.encode()).hexdigest(),
        )

    def _dledger(self, name="design.db"):
        return PersistentDesignLedger(self.ledger_dir / name)

    def _gledger(self, name="genesis.db"):
        from omnia_dev_engine.cognitive.cognitive_genesis_v1 import (
            PersistentGenesisLedger,
        )
        return PersistentGenesisLedger(self.ledger_dir / name)

    def _cid(self, name):
        return f"{_HELPER_MODULE}:{name}"

    def _seed(self, dledger, caps, outcome, nonce):
        reg = _make_registry([
            (_HELPER_MODULE, n, "function")
            for n in ("zero_one", "add_one", "answer", "boom")
        ])
        design = LoopDesign(
            genesis_id="seeded",
            objective="seeded:" + nonce,
            bindings=tuple(
                {"capability_id": f"{_HELPER_MODULE}:{c}",
                 "role": f"stage-{i}"}
                for i, c in enumerate(caps, start=1)
            ),
            rationale="seeded",
            ledger_sha256=hashlib.sha256(nonce.encode()).hexdigest(),
            registry_sha256=reg["registry_sha256"],
        )
        dledger.record(design, outcome=outcome)


class ConstructionTests(PolicyEngineSupport):

    def test_version_tag(self):
        self.assertEqual(
            POLICY_ENGINE_VERSION, "cognitive_policy_engine_v1"
        )

    def test_rejects_missing_repo_root(self):
        with self.assertRaises(PolicyEngineError) as ctx:
            CognitivePolicyEngineV1(
                self._helpers_dir / "no" / "such"
            )
        self.assertIn("REPO_ROOT_MISSING", str(ctx.exception))


class MemoryTests(PolicyEngineSupport):

    def test_persist_restore_roundtrip_across_fresh_engine(self):
        dledger = self._dledger()
        self._seed(dledger, ["boom"],
                   DESIGN_OUTCOME_APPLIED_FAILED, "a")
        policy = self.evolver.evolve(design_ledger=dledger)
        path = self.engine.persist(policy, self.mem_dir)
        self.assertTrue(path.is_file())
        fresh = CognitivePolicyEngineV1(self._helpers_dir)
        restored = fresh.restore(self.mem_dir)
        self.assertEqual(
            restored.policy_sha256, policy.policy_sha256)
        self.assertEqual(restored.banned, policy.banned)
        self.assertEqual(restored.preferred, policy.preferred)
        self.assertEqual(restored.stats, policy.stats)
        self.assertTrue(verify_policy(restored))
        dledger.close()

    def test_persist_is_deterministic_bytes(self):
        policy = self._policy(
            rows=[(f"{_HELPER_MODULE}:answer", 1, 1, 0)],
            preferred=[f"{_HELPER_MODULE}:answer"], nonce="d")
        p1 = self.engine.persist(policy, self.mem_dir, "a.json")
        first = p1.read_bytes()
        p2 = self.engine.persist(policy, self.mem_dir, "a.json")
        self.assertEqual(p1, p2)
        self.assertEqual(first, p2.read_bytes())

    def test_persist_rejects_invalid_inputs(self):
        policy = self._policy(nonce="p")
        for bad in (None, "policy", 5):
            with self.assertRaises(PolicyEngineError) as ctx:
                self.engine.persist(bad, self.mem_dir)
            self.assertIn("INVALID_POLICY", str(ctx.exception))
        tampered = self._policy(rows=[("x", 1, 1, 0)], nonce="t")
        object.__setattr__(tampered, "banned", ("y",))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.persist(tampered, self.mem_dir)
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))
        for bad_name in ("", "sub/dir.json", 5, None):
            with self.assertRaises(PolicyEngineError) as ctx:
                self.engine.persist(
                    policy, self.mem_dir, name=bad_name)
            self.assertIn("INVALID_NAME", str(ctx.exception))

    def test_restore_missing_memory_hard_stops(self):
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.restore(self.mem_dir)
        self.assertIn("POLICY_MEMORY_MISSING", str(ctx.exception))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.restore(self.mem_dir, name="missing.json")
        self.assertIn("POLICY_MEMORY_MISSING", str(ctx.exception))

    def test_restore_rejects_corrupt_memory(self):
        policy = self._policy(nonce="c")
        self.engine.persist(policy, self.mem_dir, "c.json")
        (self.mem_dir / "c.json").write_bytes(b"{not json")
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.restore(self.mem_dir, "c.json")
        self.assertIn("POLICY_MEMORY_CORRUPT", str(ctx.exception))
        envelope = {
            "policy_memory_version": "someone_else_v9",
            "policy_sha256": "0" * 64,
            "policy": {},
        }
        (self.mem_dir / "c.json").write_bytes(_canonical(envelope))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.restore(self.mem_dir, "c.json")
        self.assertIn("POLICY_MEMORY_CORRUPT", str(ctx.exception))
        envelope["policy_memory_version"] = POLICY_ENGINE_VERSION
        envelope["policy"] = {"policy_version": "x"}
        (self.mem_dir / "c.json").write_bytes(_canonical(envelope))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.restore(self.mem_dir, "c.json")
        self.assertIn("POLICY_MEMORY_CORRUPT", str(ctx.exception))

    def test_restore_detects_digest_mismatch_fail_closed(self):
        policy = self._policy(nonce="m")
        self.engine.persist(policy, self.mem_dir, "m.json")
        envelope = json.loads(
            (self.mem_dir / "m.json").read_text(encoding="utf-8"))
        envelope["policy"]["banned"] = ["evil:capability"]
        (self.mem_dir / "m.json").write_bytes(_canonical(envelope))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.restore(self.mem_dir, "m.json")
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))


class MergeTests(PolicyEngineSupport):

    def test_merge_requires_verified_nonempty_policies(self):
        for bad in ([], (), "policies", 5):
            with self.assertRaises(PolicyEngineError) as ctx:
                self.engine.merge(bad)
            self.assertIn("INVALID_POLICIES", str(ctx.exception))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.merge(
                [self._policy(nonce="a"), "not-a-policy"])
        self.assertIn("INVALID_POLICIES", str(ctx.exception))
        tampered = self._policy(rows=[("x", 1, 1, 0)], nonce="t")
        object.__setattr__(tampered, "stats", ())
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.merge([tampered])
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))

    def test_merge_rules_over_summed_stats(self):
        a = self._policy(genesis="a", rows=[
            (f"{_HELPER_MODULE}:boom", 1, 0, 1),
            (f"{_HELPER_MODULE}:add_one", 1, 1, 0),
        ], nonce="a")
        b = self._policy(genesis="b", rows=[
            (f"{_HELPER_MODULE}:add_one", 1, 0, 1),
            (f"{_HELPER_MODULE}:answer", 1, 1, 0),
        ], nonce="b")
        merged = self.engine.merge([a, b])
        self.assertEqual(merged.banned,
                         (f"{_HELPER_MODULE}:boom",))
        self.assertEqual(
            merged.preferred,
            (f"{_HELPER_MODULE}:add_one",
             f"{_HELPER_MODULE}:answer"),
        )
        self.assertEqual(merged.stats, (
            (f"{_HELPER_MODULE}:add_one", 2, 1, 1),
            (f"{_HELPER_MODULE}:answer", 1, 1, 0),
            (f"{_HELPER_MODULE}:boom", 1, 0, 1),
        ))
        self.assertEqual(merged.genesis_id, "")
        self.assertTrue(verify_policy(merged))

    def test_merge_order_independent_and_deterministic(self):
        a = self._policy(genesis="a", rows=[
            (f"{_HELPER_MODULE}:boom", 1, 0, 1)], nonce="a")
        b = self._policy(genesis="b", rows=[
            (f"{_HELPER_MODULE}:answer", 2, 2, 0)], nonce="b")
        ab = self.engine.merge([a, b])
        ba = self.engine.merge([b, a])
        ab_again = self.engine.merge([a, b])
        self.assertEqual(ab.policy_sha256, ba.policy_sha256)
        self.assertEqual(ab.policy_sha256, ab_again.policy_sha256)

    def test_merge_creates_new_sha_and_ledger_digest(self):
        a = self._policy(genesis="a", rows=[
            (f"{_HELPER_MODULE}:answer", 1, 1, 0)], nonce="a")
        b = self._policy(genesis="b", rows=[
            (f"{_HELPER_MODULE}:zero_one", 1, 1, 0)], nonce="b")
        merged = self.engine.merge([a, b])
        self.assertNotEqual(
            merged.policy_sha256, a.policy_sha256)
        self.assertNotEqual(
            merged.policy_sha256, b.policy_sha256)
        expected_ledger = hashlib.sha256(_canonical(sorted(
            [a.ledger_sha256, b.ledger_sha256]))).hexdigest()
        self.assertEqual(merged.ledger_sha256, expected_ledger)


class TuneTests(PolicyEngineSupport):

    def test_tune_neutral_policy_defaults(self):
        strategy = self.engine.tune(self._policy(nonce="n"))
        self.assertEqual(strategy.max_stages, 2)
        self.assertEqual(strategy.objective_prefix, "tuned-neutral")
        self.assertEqual(
            strategy.policy_sha256,
            self._policy(nonce="n").policy_sha256,
        )

    def test_tune_high_ratio_keeps_two_stages(self):
        policy = self._policy(rows=[
            (f"{_HELPER_MODULE}:answer", 2, 2, 0),
            (f"{_HELPER_MODULE}:zero_one", 1, 1, 0),
        ], nonce="h")
        strategy = self.engine.tune(policy)
        self.assertEqual(strategy.max_stages, 2)
        self.assertEqual(
            strategy.objective_prefix,
            "tuned-" + policy.policy_sha256[:12],
        )

    def test_tune_low_ratio_drops_to_one_stage(self):
        policy = self._policy(rows=[
            (f"{_HELPER_MODULE}:answer", 4, 1, 3),
        ], nonce="l")
        strategy = self.engine.tune(policy)
        self.assertEqual(strategy.max_stages, 1)
        self.assertEqual(
            strategy.objective_prefix,
            "tuned-" + policy.policy_sha256[:12],
        )

    def test_tune_deterministic_frozen_and_sha_pinned(self):
        policy = self._policy(rows=[
            (f"{_HELPER_MODULE}:answer", 2, 2, 0)], nonce="f")
        s1 = self.engine.tune(policy)
        s2 = self.engine.tune(policy)
        self.assertEqual(s1, s2)
        self.assertIsInstance(s1, TunedStrategy)
        self.assertEqual(len(s1.policy_sha256), 64)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            s1.max_stages = 5  # type: ignore[misc]

    def test_tune_rejects_invalid_and_tampered(self):
        for bad in (None, "policy", 5):
            with self.assertRaises(PolicyEngineError) as ctx:
                self.engine.tune(bad)
            self.assertIn("INVALID_POLICY", str(ctx.exception))
        tampered = self._policy(rows=[("x", 1, 1, 0)], nonce="t")
        object.__setattr__(tampered, "preferred", ("y",))
        with self.assertRaises(PolicyEngineError) as ctx:
            self.engine.tune(tampered)
        self.assertIn("TAMPERED_POLICY", str(ctx.exception))


class WiredTests(PolicyEngineSupport):

    def test_engine_closes_the_full_meta_chain(self):
        # Genesis A: the evolved loop runs and boom fails -> policy A.
        reg = _make_registry([
            (_HELPER_MODULE, n, "function")
            for n in ("zero_one", "add_one", "answer", "boom")
        ])
        g1 = self._gledger("a-g.db")
        d1 = self._dledger("a-d.db")
        self.evolved.run(
            genesis_id="engine-a",
            genesis_ledger=g1,
            design_ledger=d1,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=2,
            registry=reg,
        )
        policy_a = self.evolver.evolve(design_ledger=d1)
        self.assertIn(self._cid("boom"), policy_a.banned)
        # MEMORY: policy A survives into a fresh engine.
        self.engine.persist(policy_a, self.mem_dir)
        fresh = CognitivePolicyEngineV1(self._helpers_dir)
        restored = fresh.restore(self.mem_dir)
        self.assertEqual(
            restored.policy_sha256, policy_a.policy_sha256)
        # Sibling genesis B: its own policy (boom failed, answer ok).
        d2 = self._dledger("b-d.db")
        self._seed(d2, ["boom"],
                   DESIGN_OUTCOME_APPLIED_FAILED, "b1")
        self._seed(d2, ["answer"],
                   DESIGN_OUTCOME_APPLIED_OK, "b2")
        policy_b = self.evolver.evolve(design_ledger=d2)
        # FEDERATION: merge A + B deterministically.
        merged = self.engine.merge([restored, policy_b])
        self.assertIn(self._cid("boom"), merged.banned)
        self.assertIn(self._cid("answer"), merged.preferred)
        # SELF-TUNING: the merged stats choose the cycle parameters.
        strategy = self.engine.tune(merged)
        self.assertIn(strategy.max_stages, (1, 2))
        self.assertTrue(
            strategy.objective_prefix.startswith("tuned-"))
        # The tuned strategy drives the next real evolved run.
        run2 = self.evolved.run(
            genesis_id="engine-a",
            genesis_ledger=g1,
            design_ledger=d1,
            workspace_root=self.workspace,
            allowed_root=self.allowed_root,
            cycles=1,
            registry=reg,
            objective_prefix=strategy.objective_prefix,
            max_stages=strategy.max_stages,
        )
        self.assertEqual(run2["cycles_run"], 1)
        self.assertTrue(
            run2["cycle_reports"][0]["objective"].startswith(
                strategy.objective_prefix))
        g1.close()
        d1.close()
        d2.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
