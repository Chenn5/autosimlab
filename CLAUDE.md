# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AutoSimLab is a Python 3.12 automation system for DFT/AIMD/ML-MD/ML computational simulation workflows on HPC clusters, controlled from macOS. The pipeline is: `submit -> queued/running -> live monitor -> postprocessing -> analysis -> report`. Current focus is **live monitor quality** for CP2K spec-driven workflows.

## Build & Install

```bash
# Create venv and install in editable mode
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Or use `./deploy_mac.command` for full deployment (venv, pip install, config import, optional worker).

## Running Tests

```bash
pytest -q                                    # full suite
pytest -q tests/test_scheduler.py            # single module
pytest -q tests/test_cp2k_monitor.py -k "test_name"  # single test
```

Tests use fake runners/brokers — no real VPN/SSH/scheduler needed.

## CLI Entry Points

```bash
python3 scripts/autosimlab ...          # main CLI (calls hpcctl.main)
python3 scripts/autosimlab-net ...      # network CLI (calls netctl.main)
```

Both scripts add `src/` to sys.path. The package is installed editable from `src/`.

## Architecture

### Module Layout

- **`src/autosimlab/`** — canonical package (20 core modules + `cp2k/` subpackage)
- **`src/netbroker/`** — compatibility import layer only; no business logic here
- **`autosimlab_cp2k_codex_pack/`** — in-repo CP2K task contracts (specs, templates, schemas, catalogs)
- **`tests/`** — 18 test modules + `fixtures/cp2k/` for golden renders and render contexts

### Core Modules

| Module | Role |
|---|---|
| `hpcctl.py` | Main CLI argparse dispatcher (login, submit, sync, resources, dashboard, run, worker) |
| `netctl.py` | Network CLI (doctor, sync-rules, ensure, down) |
| `orchestrator.py` | `AutoSimLabBroker` — VPN readiness, SSH, rsync, scheduler probes, submission |
| `automation.py` | `AutomationService` — run repository, approvals, worker loop, live monitoring (~490KB) |
| `dashboard.py` | stdlib HTTP server, API endpoints, session logic |
| `dashboard_ui.py` | Single embedded HTML/CSS/JS string for the UI (~350KB) |
| `monitoring.py` | Monitor schema registry, override persistence, task auto-detection |
| `scheduler.py` | PBS/Slurm parsing and queue recommendation (pure logic, no side effects) |
| `config.py` | Config loading from `~/Library/Application Support/autosimlab/config/net/` |
| `models.py` | Core dataclasses |
| `job_templates.py` | PBS/Slurm job script generation |

### CP2K Subpackage (`src/autosimlab/cp2k/`)

Spec-driven pipeline with 14 modules:

`pack.py` (discovery/validation) → `repository.py` (task registry) → `context.py` (render context) → `rendering.py` (Jinja2) → `preparation.py` (input prep) → `launcher.py` (submission) → `monitor.py` (live state machine) → `restart.py` (WFN/checkpoint) → `analysis.py` (post-processing) → `parsers.py` (output parsing)

Plus: `validation.py`, `models.py`, `geoopt_eta.py`, `errors.py`

### CP2K Task Pack (`autosimlab_cp2k_codex_pack/`)

- `catalog/task_catalog.yaml` — task metadata registry
- `catalog/parser_catalog.yaml` — output parser definitions
- `catalog/decision_rules.yaml` — monitoring warn/stall/stop rules
- `catalog/restart_levels.yaml` — restart configuration
- `task_specs/*.yaml` — 12 task specifications (aimd, geo_opt, cell_opt, band, pdos, vibrational, sp)
- `templates/*.inp.j2` — Jinja2 CP2K input templates
- `schemas/task_spec.schema.json` — JSON Schema for spec validation

## Key Design Invariants

- **`submit_root` stays remote** — config loading preserves `~/...` unexpanded
- **Scheduler parsing is isolated** — pure logic in `scheduler.py`, side effects in `orchestrator.py`
- **`autosimlab` is canonical** — `netbroker` exists only for legacy import forwarding
- **Spec-driven execution** — CP2K workflows driven by YAML task specs + JSON schema, not hardcoded
- **Dashboard = backend + single UI string** — backend contract in `dashboard.py`, frontend in `dashboard_ui.py`

## Runtime Paths

- State: `~/Library/Application Support/autosimlab/state.json`
- Database: `~/Library/Application Support/autosimlab/runs.sqlite3`
- Runs: `~/Library/Application Support/autosimlab/runs/<run_id>/`
- Imported: `~/Library/Application Support/autosimlab/imported_runs/<run_id>/`
- Config: `~/Library/Application Support/autosimlab/config/net/{profiles,targets,monitoring}.yaml`
- Repo `config/net/` has samples only — never write real cluster config there

## Editing Guidelines

- When changing task-profile logic: update `models.py`, `scheduler.py`, and CLI/dashboard tests together
- When changing live monitor: review `automation.py`, dashboard views, and worker loop together
- When changing CP2K restart: review `automation.py`, `cp2k/restart.py`, `cp2k/context.py`, and dashboard restart views together
- When adding a CP2K task: follow the full checklist in AGENTS.md (spec + template + monitoring + restart + analysis + tests)
- Mixed Chinese/English in user-facing text is acceptable; match nearby context

## Code Style

- Dataclasses for structured state
- Helper functions for parsing/formatting
- Explicit runtime errors with actionable messages
- Standard library first (stdlib HTTP server, no Flask/Django)
- Match existing style in the file you're editing
