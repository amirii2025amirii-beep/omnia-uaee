import importlib.util
from pathlib import Path
MODULE = Path(__file__).resolve().parents[1] / 'generated' / 'omnia_capability_registry.py'
SPEC = importlib.util.spec_from_file_location('generated_module', MODULE)
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)
def test_health_check():
    result = MOD.health_check()
    assert result == {'module': 'omnia_capability_registry', 'status': 'GENERATED'}
