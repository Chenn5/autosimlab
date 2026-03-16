# AGENTS.md

## Project Snapshot

- This repo is `netbroker`, a Python 3.12 macOS-first helper for HPC access and job orchestration.
- Core responsibilities:
  - ensure the right GUI VPN is up before cluster access
  - keep Clash DIRECT rules limited to the minimum required targets
  - inspect PBS/Slurm resources and recommend queues
  - support SSH login, rsync sync/fetch, dashboard-based submission, and automation runs
- The package is intentionally lightweight: stdlib + `PyYAML`, no web framework, no frontend build chain.

## Development Entry Points

- Use repo-local scripts instead of assuming an installed package:
  - `python3 scripts/netctl doctor`
  - `python3 scripts/netctl sync-rules --no-apply`
  - `python3 scripts/netctl ensure <target>`
  - `python3 scripts/hpcctl resources <target>`
  - `python3 scripts/hpcctl dashboard --open`
  - `python3 scripts/hpcctl prepare-submit <target> --open`
  - `python3 scripts/hpcctl run list`
  - `python3 scripts/hpcctl worker --once`
- `scripts/netctl` and `scripts/hpcctl` prepend `src/` to `sys.path`; running from the repo root is the normal dev workflow.

## Repo Map

- `src/netbroker/models.py`
  - Shared dataclasses and task-profile normalization.
- `src/netbroker/config.py`
  - Loads YAML from `config/net/*.yaml` into dataclasses.
- `src/netbroker/orchestrator.py`
  - `NetBroker`, the main integration layer for VPN readiness, SSH commands, rsync, scheduler probes, and submission.
- `src/netbroker/scheduler.py`
  - Pure parsing and recommendation logic for PBS/Slurm snapshots.
- `src/netbroker/hpcctl.py`
  - HPC CLI parser and human-readable printers.
- `src/netbroker/netctl.py`
  - VPN/Clash CLI parser and output formatting.
- `src/netbroker/dashboard.py`
  - stdlib HTTP server + dashboard API endpoints + upload submission flow.
- `src/netbroker/dashboard_ui.py`
  - Embedded HTML/CSS/JS string. No template engine, no asset pipeline.
- `src/netbroker/job_templates.py`
  - Generated PBS templates for supported software/targets.
- `src/netbroker/automation.py`
  - SQLite-backed run repository, approvals, worker loop, CP2K automation, live monitoring.
- `src/netbroker/system.py`
  - `CommandRunner` abstraction used heavily by tests.
- `src/netbroker/runtime.py`
  - Small JSON state store for last-target runtime state.
- `config/net/*.yaml`
  - Editable operator config for VPN profiles, HPC targets, and monitoring thresholds.
- `tests/`
  - Primary safety net. These are unit tests with fake runners/brokers, not live cluster integration tests.
- `launchd/com.chenn.netbroker.worker.plist`
  - Local deployment example for the automation worker on macOS.

## Important Invariants

- Preserve remote `submit_root` semantics.
  - `config.py` intentionally loads `targets.yaml` with `preserve_keys={"submit_root"}` so `~/...` stays a remote path, not a locally expanded one.
- Keep routing narrow by default.
  - `NetBroker._runtime_target()` resolves `ssh_alias` via `ssh -G` and adds the resolved login host to rule identities.
  - Do not broaden `resource_ips` / `resource_domains` / `resource_cidrs` without a real cluster need.
- Scheduler parsing is split from orchestration on purpose.
  - Parsing and recommendation changes should usually stay in `scheduler.py`.
  - Side effects and command execution belong in `orchestrator.py`.
- Submission assumes scheduler-specific script names.
  - PBS expects `job.pbs`, Slurm expects `job.slurm`.
- Selective fetch patterns currently require `rsync`.
  - `NetBroker.build_fetch_command()` will reject non-`rsync` sync commands when `includes=` is used.
- Automation workflows are not generic yet.
  - Template generation supports `cp2k` and `vasp` on selected targets.
  - Full automation workflow implementation currently exists only for `cp2k` (`AutomationService._workflow_for`).

## Editing Guidance

- If you change task-profile policies:
  - update `models.py` policy validation
  - update queue recommendation logic in `scheduler.py`
  - update CLI/dashboard consumers and tests
- If you change scheduler output parsing:
  - keep PBS JSON fallback-to-text behavior intact
  - add/adjust tests in `tests/test_scheduler.py` and any CLI/dashboard snapshots affected
- If you change submission behavior:
  - review `orchestrator.py`, `dashboard.py`, `job_templates.py`, and `tests/test_orchestrator.py` / `tests/test_dashboard.py`
- If you change dashboard behavior:
  - backend endpoints and payload shaping live in `dashboard.py`
  - the UI is a single large string in `dashboard_ui.py`; there is no separate frontend build step
- If you change automation:
  - keep filesystem layout and DB schema compatibility in mind
  - run `tests/test_automation.py` and `tests/test_hpcctl_runs.py`
  - be careful with long-lived worker behavior and lease handling
- Large modules already exist (`automation.py`, `dashboard.py`, `dashboard_ui.py`, `scheduler.py`).
  - Prefer focused helper extraction and targeted edits over broad rewrites unless the task explicitly asks for refactoring.

## Runtime Data And Side Effects

- Local state file:
  - `~/Library/Application Support/netbroker/state.json`
- Automation DB:
  - `~/Library/Application Support/netbroker/runs.sqlite3`
- CP2K automation run artifacts:
  - created under `<input_dir>/../runs/<run_id>/`
  - subdirs include `inputs`, `submit`, `raw_results`, `parsed`, `figures`, `report`
- Launchd plist paths are user-specific in this repo. Treat them as local deployment examples, not portable defaults.

## Testing Expectations

- Main test command:
  - `pytest -q`
- Useful targeted runs:
  - `pytest -q tests/test_scheduler.py`
  - `pytest -q tests/test_orchestrator.py`
  - `pytest -q tests/test_dashboard.py`
  - `pytest -q tests/test_automation.py`
  - `pytest -q tests/test_hpcctl_runs.py`
- Prefer unit tests with fake runners/brokers over live VPN, Clash, SSH, or scheduler dependencies.
- When touching command execution paths, inject or patch `CommandRunner` instead of requiring real system state.

## Code Style Notes

- Match the existing style:
  - dataclasses for structured payloads
  - small helper functions for parsing/formatting
  - explicit `RuntimeError` messages with actionable detail
  - standard library first
- No formatter, linter, or type checker config is currently present in the repo.
- User-facing text is mixed Chinese/English today. Match nearby copy rather than forcing one language everywhere.

## Practical Checklist Before You Finish

- Run `pytest -q` at minimum for meaningful code changes.
- If you changed config shape or defaults, check `README.md` and the sample YAML files.
- If you changed queue recommendations or submission defaults, verify both CLI and dashboard call paths.
- If you touched upload exclusions or generated templates, keep `README.md` aligned with actual behavior.
