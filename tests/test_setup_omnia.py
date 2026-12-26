"""Tests for Phase 96 setup (synthetic demo, fail-closed audit)."""
import builtins

import pytest

import setup_omnia
from setup_omnia import SetupError, run_synthetic_demo


def test_synthetic_demo_end_to_end(tmp_path):
    r = run_synthetic_demo(str(tmp_path))
    assert r["unknown_status"] == "UNKNOWN"
    assert r["supported_status"] == "SUPPORTED"
    assert r["hash_match"] is True
    assert r["deny_unknown"] == "DENY"
    assert r["deny_no_policy"] == "DENY"
    assert r["allow"] == "ALLOW"
    assert r["federation"]["appended"] == 1
    assert r["federation"]["conflicts"] == []
    assert r["manifest_a_entries"] == 2


def test_full_audit_fail_closed_without_data(
        tmp_path, monkeypatch):
    monkeypatch.setattr(setup_omnia, "INV", str(tmp_path))
    with pytest.raises(SetupError) as e:
        setup_omnia.run_full_audit()
    assert "AUDIT_DATA_MISSING" in str(e.value)


def test_check_env_ok_and_missing_pytest(monkeypatch):
    setup_omnia.check_env()
    real_import = builtins.__import__

    def fake(name, *args, **kwargs):
        if name == "pytest":
            raise ImportError("no pytest")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake)
    with pytest.raises(SetupError) as e:
        setup_omnia.check_env()
    assert "PYTEST_MISSING" in str(e.value)
