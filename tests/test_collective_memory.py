import tempfile
import unittest
from pathlib import Path

from omnia_dev_engine.trust_core_v1.collective_memory import (
    CollectiveMemoryStore,
    GovernedCollectiveMemory,
    MemoryEntry,
)
from omnia_dev_engine.trust_core_v1.runtime_facade import GovernedRuntime

KEY = b"collective-memory-test-key-000000000000"[:32]
FIXED_TS = "2026-01-01T00:00:00+00:00"


def entry(entry_id: str, key: str = "fact", content: str = "c", agent_id: str = "agent-1", refs: tuple[str, ...] = ()) -> MemoryEntry:
    return MemoryEntry(entry_id=entry_id, agent_id=agent_id, key=key, content=content, created_at=FIXED_TS, refs=refs)


class TestMemoryEntry(unittest.TestCase):
    def test_rejects_empty_fields(self) -> None:
        with self.assertRaises(ValueError):
            entry("m-1", key="  ")
        with self.assertRaises(ValueError):
            entry("m-1", refs=(" ",))


class TestGovernedCollectiveMemory(unittest.TestCase):
    def _setup(self, d: str, allow: bool = True):
        rt = GovernedRuntime(signing_key=KEY)
        store = CollectiveMemoryStore(Path(d) / "memory.jsonl")
        memory = GovernedCollectiveMemory(rt, store)
        if allow:
            memory.allow_writing()
        return rt, memory, store

    def test_write_executes_with_signed_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, store = self._setup(d)
            result = memory.write(execution_id="m-1", entry=entry("e-1", "fact:1", "capital: paris"))
            self.assertEqual(result["status"], "EXECUTED")
            self.assertTrue(store.has("e-1"))
            self.assertEqual(result["stored"]["receipt_digest"], result["receipt"].output_digest)
            self.assertTrue(memory.verify_chain())
            rt.close()

    def test_default_deny_blocks_write(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, store = self._setup(d, allow=False)
            result = memory.write(execution_id="m-2", entry=entry("e-1"))
            self.assertEqual(result["status"], "BLOCKED_BY_GATE")
            self.assertEqual(store.count(), 0)
            rt.close()

    def test_duplicate_entry_id_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, store = self._setup(d)
            memory.write(execution_id="m-3", entry=entry("e-1"))
            with self.assertRaises(ValueError) as ctx:
                memory.write(execution_id="m-4", entry=entry("e-1", content="other"))
            self.assertIn("DUPLICATE_ENTRY_ID", str(ctx.exception))
            self.assertEqual(store.count(), 1)
            rt.close()

    def test_dangling_ref_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, store = self._setup(d)
            with self.assertRaises(ValueError) as ctx:
                memory.write(execution_id="m-5", entry=entry("e-1", refs=("ghost",)))
            self.assertIn("DANGLING_REF:ghost", str(ctx.exception))
            rt.close()

    def test_read_filters_by_key_and_agent(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, store = self._setup(d)
            memory.write(execution_id="m-6", entry=entry("e-1", "fact", "a", agent_id="agent-1"))
            memory.write(execution_id="m-7", entry=entry("e-2", "fact", "b", agent_id="agent-2"))
            memory.write(execution_id="m-8", entry=entry("e-3", "note", "c", agent_id="agent-1"))
            self.assertEqual(len(memory.read("fact")), 2)
            self.assertEqual(len(memory.read("fact", agent_id="agent-1")), 1)
            self.assertEqual(memory.latest("fact")["entry"]["content"], "b")
            rt.close()

    def test_ref_chain_between_entries(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, store = self._setup(d)
            memory.write(execution_id="m-9", entry=entry("e-1", "origin", "first"))
            result = memory.write(execution_id="m-10", entry=entry("e-2", "followup", "second", refs=("e-1",)))
            self.assertEqual(result["status"], "EXECUTED")
            self.assertTrue(memory.verify_chain())
            rt.close()

    def test_replay_blocked_without_store_growth(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, store = self._setup(d)
            memory.write(execution_id="m-11", entry=entry("e-1"))
            result = memory.write(execution_id="m-11", entry=entry("e-2"))
            self.assertEqual(result["status"], "BLOCKED_BY_GATE")
            self.assertIn("DUPLICATE_EXECUTION_ID", result["error_note"])
            self.assertEqual(store.count(), 1)
            rt.close()

    def test_persistence_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            rt, memory, store = self._setup(d)
            memory.write(execution_id="m-12", entry=entry("e-1", "fact", "one"))
            memory.write(execution_id="m-13", entry=entry("e-2", "fact", "two"))
            rt.close()
            path = Path(d) / "memory.jsonl"
            reloaded = CollectiveMemoryStore(path)
            self.assertEqual(reloaded.count(), 2)
            self.assertTrue(reloaded.verify_chain())
            lines = path.read_text(encoding="utf-8").splitlines()
            tampered = lines[0].replace('"one"', '"onX"')
            path.write_text("\n".join([tampered] + lines[1:]) + "\n", encoding="utf-8")
            self.assertFalse(CollectiveMemoryStore(path).verify_chain())


if __name__ == "__main__":
    unittest.main()
