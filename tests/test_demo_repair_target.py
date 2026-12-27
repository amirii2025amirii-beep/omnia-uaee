import hashlib

from tools.demo_repair_target import stable_id


def test_stable_id_deterministic_hash():
    text = "omnia"
    want = "omnia-" + hashlib.sha256(text.encode()).hexdigest()[:12]
    assert stable_id(text) == want


def test_stable_id_snapshot_from_test_writer_draft():
    """Adopted from the Test-Writer demo draft (ROADMAP section 13):
    snapshot of current behavior, maintainer-reviewed."""
    assert stable_id("sample_input_0") == "omnia-07ed393a17f3"
