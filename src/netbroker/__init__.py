"""Compatibility package that forwards legacy netbroker imports to autosimlab."""

from __future__ import annotations

import importlib
import sys

from autosimlab import __version__

__all__ = ["__version__"]

_COMPAT_MODULES = (
    "automation",
    "clash",
    "config",
    "dashboard",
    "dashboard_ui",
    "hpcctl",
    "job_templates",
    "keychain",
    "models",
    "netctl",
    "orchestrator",
    "runtime",
    "scheduler",
    "sshconfig",
    "system",
    "vpn",
)

for _module_name in _COMPAT_MODULES:
    _module = importlib.import_module(f"autosimlab.{_module_name}")
    globals()[_module_name] = _module
    sys.modules[f"{__name__}.{_module_name}"] = _module

del _module
del _module_name
del importlib
del sys
