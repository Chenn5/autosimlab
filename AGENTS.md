# AGENTS.md

## Project Snapshot

- This repo is `AutoSimLab`, a Python 3.12 automation system for computational simulation workflows.
- Long-term pipeline:
  - `submit -> queued/running -> live monitor -> postprocessing -> analysis -> writing report`
- Current development focus:
  - make live monitoring robust across different simulation task types
  - today the strongest built-out path is `CP2K AIMD`

## Primary Entry Points

- Main CLI:
  - `python3 scripts/autosimlab ...`
- Network / VPN CLI:
  - `python3 scripts/autosimlab-net ...`
- Local dashboard launcher:
  - `./AutoSimLab Local Testing.command`
- Remote dashboard launcher:
  - `./AutoSimLab Remote Access.command`
- Stop launcher:
  - `./Stop AutoSimLab.command`

Useful commands:

- `python3 scripts/autosimlab-net doctor`
- `python3 scripts/autosimlab-net sync-rules`
- `python3 scripts/autosimlab resources <target>`
- `python3 scripts/autosimlab dashboard --open`
- `python3 scripts/autosimlab dashboard-session --open`
- `python3 scripts/autosimlab run list`
- `python3 scripts/autosimlab worker --once`
- `./Stop AutoSimLab.command`

## Repo Map

- `src/autosimlab/`
  - canonical implementation
- `src/autosimlab/orchestrator.py`
  - VPN readiness, SSH, rsync, scheduler probes, submission orchestration
- `src/autosimlab/scheduler.py`
  - pure PBS / Slurm parsing and queue recommendation logic
- `src/autosimlab/dashboard.py`
  - stdlib HTTP server, API endpoints, upload flows, session dashboard logic
- `src/autosimlab/dashboard_ui.py`
  - embedded HTML/CSS/JS for the live monitor UI
- `src/autosimlab/automation.py`
  - run repository, approvals, worker loop, live monitoring
- `src/autosimlab/cli.py`
  - main CLI entry module
- `src/autosimlab/network_cli.py`
  - network helper CLI entry module
- `src/netbroker/`
  - compatibility import layer only; keep it thin
- `config/net/`
  - operator-edited sample config
- `launchd/com.chenn.autosimlab.worker.plist`
  - local macOS worker deployment example

## Important Invariants

- `submit_root` must stay a remote path.
  - config loading intentionally preserves `submit_root` so `~/...` is not expanded locally.
- Routing should stay minimal by default.
  - target identities are derived from `ssh -G` resolution and explicit resource lists.
- Keep scheduler parsing isolated from orchestration.
  - parsing / recommendation changes belong in `scheduler.py`
  - side effects belong in `orchestrator.py`
- The canonical package is `autosimlab`.
  - `netbroker` exists only to forward legacy Python imports
  - do not reintroduce business logic under `src/netbroker/`
- Current product emphasis is live monitor quality, not feature breadth.
  - when choosing between a broad new surface area and deeper live-monitor correctness, prefer the latter unless the task says otherwise

## Runtime Paths

- Current app support paths:
  - `~/Library/Application Support/autosimlab/state.json`
  - `~/Library/Application Support/autosimlab/runs.sqlite3`
- Legacy fallback:
  - if only the old `netbroker` state/db file exists, the code migrates it once into the new `autosimlab` location
- Sample remote submission roots:
  - `~/autosimlab-runs/...`

## Editing Guidance

- If you change task-profile logic:
  - update validation in `models.py`
  - update recommendation logic in `scheduler.py`
  - update CLI/dashboard tests
- If you change live monitor behavior:
  - review `automation.py`, dashboard run views, and worker loop behavior together
  - protect structured signals such as progress, health state, reasons, ETA, and recommendation
- If you change dashboard behavior:
  - backend contract lives in `dashboard.py`
  - frontend is a single embedded string in `dashboard_ui.py`
- If you touch naming or paths:
  - `autosimlab` is the canonical slug
  - `netbroker` references should only remain in compatibility or legacy migration paths

## Testing Expectations

- Main suite:
  - `pytest -q`
- High-signal targeted runs:
  - `pytest -q tests/test_scheduler.py`
  - `pytest -q tests/test_dashboard.py`
  - `pytest -q tests/test_automation.py`
  - `pytest -q tests/test_compat_imports.py`
- Prefer fake runners and fake brokers over real VPN / SSH / scheduler dependencies.

## Code Style Notes

- Match the existing style:
  - dataclasses for structured state
  - helper functions for parsing and formatting
  - explicit runtime errors with actionable wording
  - standard library first
- Mixed Chinese / English user-facing text is acceptable; match nearby context.

## Before Finishing

- Run `pytest -q`
- If you touched product framing, keep `README.md` and `AGENTS.md` aligned
- If you changed names or paths, sweep for stale workspace names, stale script names, and stale `netbroker` product references
