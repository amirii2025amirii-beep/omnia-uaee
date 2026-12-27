import hashlib

from tools.demo_repair_target import stable_id


def test_stable_id_deterministic_hash():
    text = "omnia"
    want = "omnia-" + hashlib.sha256(text.encode()).hexdigest()[:12]
    assert stable_id(text) == want
