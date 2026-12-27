import hashlib


def stable_id(text):
    """Demo target (Phase 98): deterministic short id."""
    return "omnia-" + hashlib.sha256(text.encode()).hexdigest()[:12]
