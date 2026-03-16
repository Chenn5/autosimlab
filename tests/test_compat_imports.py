import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def test_legacy_netbroker_imports_alias_autosimlab_modules() -> None:
    import autosimlab.hpcctl as new_hpcctl
    import autosimlab.automation as new_automation
    import netbroker.hpcctl as legacy_hpcctl
    import netbroker.automation as legacy_automation

    assert legacy_hpcctl is new_hpcctl
    assert legacy_automation is new_automation
