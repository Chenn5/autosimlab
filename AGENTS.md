# AGENTS.md

## Project Snapshot

- This repo is `AutoSimLab`, a Python 3.12 automation system for computational simulation workflows.
- Long-term pipeline:
  - `submit -> queued/running -> live monitor -> postprocessing -> analysis -> writing report`
- Current development focus:
  - make live monitoring robust across different simulation task types
  - today the strongest built-out path is the `CP2K` spec-driven chain; `AIMD` is still the most mature live-monitor path, but `geo_opt`/`cell_opt`/`band`/`pdos`/`vibrational` specs now also surface structured progress and health diagnostics
  - CP2K AIMD coverage now includes `aimd_nve_gamma` alongside `aimd_nvt_gamma` and `aimd_npt_i_gamma`
  - CP2K preparation/dashboard defaults now distinguish explicit k-point workflows from gamma-style ones: `sp_periodic_kpoints_smearing` / `geo_opt_slab_xy` / `band_structure_kpath` / `geo_opt_crystal_kpoints` / `cell_opt_crystal_kpoints` default `QS_EXTRAPOLATION` to `USE_GUESS` without `QS_EXTRAPOLATION_ORDER`, while gamma-only and AIMD paths keep `ASPC`
  - dashboard CP2K spec preview now also has a builder-first route driven by `recipe` / `system_profile` / `task_blueprint` / `patch_ids`, with optional `previous_task_blueprint` and `downstream_goal`; preview resolves the canonical `task_id` and surfaces builder assembly, parameter provenance, derived-profile, workflow-plan, and output-bundle metadata before export/submit
  - current CP2K operator flow is often `prepare-submit -> run create/import-remote -> approve -> poll/worker -> live monitor -> restart/analysis`; CLI-side `run create` / `run import-remote` also support explicit `--input-file` and `--job-name`, and `--input-file` becomes required when a CP2K input dir contains multiple `.inp` files
  - stalled CP2K runs now commonly follow `run retry -> approve --action retry -> poll/worker`; queued retry requests can be revised or withdrawn before approval, including dashboard-side queue/ppn/walltime edits, retry mode changes, restart/WFN selection, and manually confirmed `input.inp` overrides, and submit/retry attempts append `manifest.submission_history` with restart generation and source remote-dir provenance
  - run detail and retry workflows are attempt-aware: the CLI can target a specific attempt via `--attempt-index`, and the dashboard run detail can analyze, delete, and restore local attempts while preserving per-attempt restart/final-sync history
  - direct CLI operator flow outside the dashboard is often `autosimlab-net ensure -> autosimlab resources/login/submit/sync`; multi-account and `--dry-run` variants exist on the main CLI for command inspection before execution
  - EasyConnect operator flow can be app-backed or docker compose-backed; in the compose-backed path `ensure` starts the backend and opens the local web login page, while `down` stops the compose containers without deleting Docker images or tearing down the compose project, and `down --force` maps to an immediate stop timeout for the compose backend
  - Hillstone now also supports a docker compose-backed SCVPN path; in the compose-backed path `ensure` starts the backend, target probes can run through the configured local SOCKS5 endpoint, and `down` stops the compose containers without deleting Docker images or tearing down the compose project
  - a practical Hillstone rollback pattern is to keep both `hillstone` (compose-backed SCVPN) and `hillstone_app` (native macOS app) in machine-local config, then switch a target's `vpn_profile` between them without renaming the target or SSH alias
  - repo-local EasyConnect helper flow is available under `skills/autosimlab-easyconnect/`; `easyconnect_ctl.py up` starts the shared `easyconnect` VPN without requiring a target, `up --target <target>` adds a target-specific ensure check, and `stop-all` delegates to `Stop AutoSimLab.command`
  - repo-local Hillstone helper flow is available under `skills/autosimlab-hillstone/`; `hillstone_ctl.py up` starts the shared `hillstone` VPN without requiring a target, `up --target <target>` adds a target-specific ensure check, and `stop-all` delegates to `Stop AutoSimLab.command`
  - repo sample VPN compose files now default to binding EasyConnect / Hillstone proxy ports on all host interfaces so remote devices can reuse them through the service machine IP (preferably a WireGuard IP); local AutoSimLab profiles may still keep `connect.socks_proxy_host: 127.0.0.1` when they consume the proxy on the same machine
  - Docker EasyConnect / Hillstone migration now also has an encrypted `machine bundle` path via `export_machine_bundle.command -> restore_machine_bundle.command`; that bundle includes machine-local `config/net`, VPN compose directories, `~/.easyconn`, and `~/.ssh` including private keys, but still does not include `runs.sqlite3` or local run workspaces
  - if a host-side VPN compose directory such as `~/easyconnect-docker` or `~/hillstone-docker` changes and you want another machine restored from bundle to receive the same change, re-export the machine bundle; those compose directories are not part of the `autosimlab-core` image
  - prebuilt container distribution is now also supported via `export_autosimlab_core_image.command`; restore can accept `--image-archive` so a new machine can load `autosimlab-core:local` instead of building it locally, otherwise restore first reuses any existing local `autosimlab-core:local` image before falling back to a rebuild
  - when a new machine cannot reach Docker base-image sources, the practical restore fallback is `restore_machine_bundle.command --skip-rebuild` first, then rebuild later or rerun restore with proxy env vars / `--image-archive`
  - machine bundles carry only host-side source state; container-generated files under `runtime/` such as `container-ssh/config`, `container-config/net`, and router config are regenerated after restore by the container rebuild path
  - repo-only bootstrap remains supported: a new machine can clone the repo, run `deploy_mac.command`, copy sample YAML into `~/Library/Application Support/autosimlab/config/net`, and then hand-fill VPN / target / SSH settings until `autosimlab-net doctor`, `ensure`, and `resources` all pass for at least one target
  - containerized core deployment now has a first-pass `Dockerfile` / `compose.yaml` path, plus `external_proxy` and `router_proxy` backends for environments where VPN / route selection is managed outside the AutoSimLab process
  - container deployment is intended to live alongside the original local-dev flow, not replace it; the repo now also includes `scripts/autosimlab-container`, and the common helper flow is `prepare -> build -> up -> ps/smoke -> down`
  - `autosimlab-container build` regenerates container-only config / router / SSH assets from the current machine, then rebuilds the `autosimlab-core` image without starting the compose stack
  - `autosimlab-container up` regenerates container-only config / router / SSH assets from the current machine, then starts the compose stack plus a background `watch-session` helper so managed host VPN profiles can close again when the container dashboard session goes idle
  - `autosimlab-container up --build` now prefers the verified `ghcr.io/astral-sh/uv:python3.12-trixie-slim` base image, but can automatically fall back to `python:3.12-slim-bookworm` when GHCR manifest lookup fails; `--base-image <image>` remains the escape hatch for explicit overrides
  - container rebuilds now also prefer any locally cached candidate base image before remote manifest probes, and forward standard `PIP_*` mirror/index settings into `AUTOSIMLAB_PIP_*` Docker build args; `AUTOSIMLAB_MANIFEST_INSPECT_TIMEOUT` can stretch the manifest probe timeout on slow networks
  - `AutoSimLab Container Rebuild.command` now wraps the rebuild-only `autosimlab-container build` path; `AutoSimLab Container.command` and `AutoSimLab Container Remote Access.command` own container startup
  - the container launcher set now also includes a remote-access `.command` wrapper that starts the compose stack without opening a local browser and prints desktop `/` plus mobile `/mobile` remote URLs
  - launcher-driven dashboard usage is session-based via `dashboard-session`; the local/remote `.command` wrappers keep the server resident and can close VPN on idle
  - the remote access launcher now prints local `127.0.0.1` plus current LAN IPv4 URLs by default, and exposes both desktop `/` and mobile `/mobile` dashboard routes
  - launcher wrappers also expose one-off env-var overrides: local testing respects `AUTOSIMLAB_DASHBOARD_IDLE_TIMEOUT` / `AUTOSIMLAB_TERMINAL_EXIT_VPN_DELAY`, while remote access supports `AUTOSIMLAB_MOBILE_PORT` / `AUTOSIMLAB_MOBILE_BIND_HOST` / `AUTOSIMLAB_MOBILE_DISPLAY_HOST` / `AUTOSIMLAB_MOBILE_IDLE_TIMEOUT`
  - `AutoSimLab Remote Access.command` can run in URL-preview mode via `AUTOSIMLAB_MOBILE_PRINT_ONLY=1`, and container remote access launchers honor `AUTOSIMLAB_CONTAINER_DASHBOARD_PORT` / `AUTOSIMLAB_CONTAINER_DISPLAY_HOST`
  - the dashboard resource-planning panel now centers on a current recommendation plus fallback card, alongside grouped `CPU`/`GPU`/`Mixed` node buckets and per-queue load/member detail for fast dispatch checks

## Primary Entry Points

- Main CLI:
  - `python3 scripts/autosimlab ...`
- Network / VPN CLI:
  - `python3 scripts/autosimlab-net ...`
- Container deployment helper:
  - `python3 scripts/autosimlab-container ...`
- EasyConnect helper:
  - `python3 skills/autosimlab-easyconnect/scripts/easyconnect_ctl.py ...`
- Hillstone helper:
  - `python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py ...`
- Local dashboard launcher:
  - `./AutoSimLab Local Testing.command`
  - `./AutoSimLab Local Testing.app`
- Container dashboard launcher:
  - `./AutoSimLab Container.command`
  - `./AutoSimLab Container Remote Access.command`
  - `./AutoSimLab Container Rebuild.command`
- Remote dashboard launcher:
  - `./AutoSimLab Remote Access.command`
  - `./AutoSimLab Remote Access.app`
- Stop launcher:
  - `./Stop AutoSimLab.command`
- Stop container launcher:
  - `./Stop AutoSimLab Container.command`

Useful commands:

- `python3 scripts/autosimlab-net doctor`
- `python3 scripts/autosimlab-net ensure <target>`
- `python3 scripts/autosimlab-net ensure <target> --timeout <seconds>`
- `python3 scripts/autosimlab-net down`
- `python3 scripts/autosimlab-net down [name] --force`
- `python3 skills/autosimlab-easyconnect/scripts/easyconnect_ctl.py up`
- `python3 skills/autosimlab-easyconnect/scripts/easyconnect_ctl.py up --target <target>`
- `python3 skills/autosimlab-easyconnect/scripts/easyconnect_ctl.py down`
- `python3 skills/autosimlab-easyconnect/scripts/easyconnect_ctl.py down --force`
- `python3 skills/autosimlab-easyconnect/scripts/easyconnect_ctl.py doctor`
- `python3 skills/autosimlab-easyconnect/scripts/easyconnect_ctl.py stop-all`
- `python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py up`
- `python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py up --target <target>`
- `python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py down`
- `python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py down --force`
- `python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py doctor`
- `python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py stop-all`
- `python3 scripts/autosimlab login <target>`
- `python3 scripts/autosimlab login <target> --account <account> --dry-run -- <ssh args>`
- `python3 scripts/autosimlab submit <target> -- <scheduler args>`
- `python3 scripts/autosimlab submit <target> --account <account> --dry-run -- <scheduler args>`
- `python3 scripts/autosimlab sync <target> <local_path> <remote_path>`
- `python3 scripts/autosimlab sync <target> <local_path> <remote_path> --account <account> --dry-run`
- `python3 scripts/autosimlab resources <target>`
- `python3 scripts/autosimlab resources <target> --json`
- `python3 scripts/autosimlab resources <target> --account <account>`
- `python3 scripts/autosimlab dashboard --open`
- `python3 scripts/autosimlab dashboard-session --open`
- `python3 scripts/autosimlab dashboard-session --open --focus-target <target>`
- `python3 scripts/autosimlab dashboard-session --open --close-vpn-on-exit`
- `python3 scripts/autosimlab dashboard-session --open --close-vpn-on-idle --keep-running-on-idle`
- `AUTOSIMLAB_DASHBOARD_IDLE_TIMEOUT=<seconds> AUTOSIMLAB_TERMINAL_EXIT_VPN_DELAY=<seconds> ./AutoSimLab Local Testing.command`
- `AUTOSIMLAB_MOBILE_PRINT_ONLY=1 AUTOSIMLAB_MOBILE_PORT=<port> AUTOSIMLAB_MOBILE_DISPLAY_HOST=<host> ./AutoSimLab Remote Access.command`
- `python3 scripts/autosimlab prepare-submit <target> --open`
- `python3 scripts/autosimlab prepare-submit <target> --json`
- `python3 scripts/autosimlab prepare-submit <target> --open --timeout <seconds>`
- `python3 scripts/autosimlab run create --software cp2k --target <target> --input-dir ./cp2k-case`
- `python3 scripts/autosimlab run create --software cp2k --target <target> --input-dir ./cp2k-case --task-profile <task_profile> --recipe <recipe> --report-mode markdown --account <account>`
- `python3 scripts/autosimlab run create --software cp2k --target <target> --input-dir ./cp2k-case --input-file <relative.inp> --job-name <job_name>`
- `python3 scripts/autosimlab run import-remote --software cp2k --target <target> --job-id <job_id> --remote-dir <remote_dir>`
- `python3 scripts/autosimlab run import-remote --software cp2k --target <target> --job-id <job_id> --remote-dir <remote_dir> --task-profile <task_profile> --input-file <relative.inp> --job-name <job_name>`
- `python3 scripts/autosimlab run import-remote --software cp2k --target <target> --job-id <job_id> --remote-dir <remote_dir> --queue <queue> --ppn <ppn> --walltime <walltime> --account <account>`
- `python3 scripts/autosimlab run list`
- `python3 scripts/autosimlab run list --status queued,running --software cp2k`
- `python3 scripts/autosimlab run show <run_id>`
- `python3 scripts/autosimlab run show <run_id> --json`
- `python3 scripts/autosimlab run show <run_id> --attempt-index <n>`
- `python3 scripts/autosimlab run approve <run_id> --action submit`
- `python3 scripts/autosimlab run approve <run_id> --action retry --note <note> --attempt-index <n>`
- `python3 scripts/autosimlab run cancel <run_id>`
- `python3 scripts/autosimlab run cancel <run_id> --note <note>`
- `python3 scripts/autosimlab run retry <run_id> --note <note>`
- `python3 scripts/autosimlab run retry <run_id> --queue <queue> --ppn <ppn> --walltime <walltime> --retry-action-type <resume_exact|resume_warm|rerun_fresh>`
- `python3 scripts/autosimlab run retry <run_id> --attempt-index <n> --restart-file <restart_file> --resume-step <step> --wfn-file <wfn_file>`
- `python3 scripts/autosimlab run retry-withdraw <run_id> --note <note> --attempt-index <n>`
- `python3 scripts/autosimlab run analyze <run_id>`
- `python3 scripts/autosimlab run analyze <run_id> --attempt-index <n>`
- `python3 scripts/autosimlab run poll [run_id]`
- `python3 scripts/autosimlab worker --once`
- `python3 scripts/autosimlab worker --interval <seconds>`
- `python3 scripts/autosimlab-container prepare`
- `python3 scripts/autosimlab-container build`
- `python3 scripts/autosimlab-container build --base-image <image>`
- `AUTOSIMLAB_MANIFEST_INSPECT_TIMEOUT=<seconds> python3 scripts/autosimlab-container build`
- `python3 scripts/autosimlab-container up`
- `python3 scripts/autosimlab-container up --no-worker`
- `python3 scripts/autosimlab-container up --no-router`
- `python3 scripts/autosimlab-container up --build --dashboard-port <port>`
- `python3 scripts/autosimlab-container up --build --base-image <image>`
- `PIP_INDEX_URL=<index_url> PIP_EXTRA_INDEX_URL=<extra_index_url> PIP_TRUSTED_HOST=<host> python3 scripts/autosimlab-container up --build`
- `python3 scripts/autosimlab-container ps`
- `AUTOSIMLAB_CONTAINER_DASHBOARD_PORT=<port> AUTOSIMLAB_CONTAINER_DISPLAY_HOST=<host> ./AutoSimLab Container Remote Access.command`
- `python3 scripts/autosimlab-container smoke [target ...]`
- `python3 scripts/autosimlab-container smoke --timeout <seconds> [target ...]`
- `python3 scripts/autosimlab-container watch-session --dashboard-port <port> --poll-interval <seconds>`
- `python3 scripts/autosimlab-container down`
- `./export_app_support_config.command`
- `./export_machine_bundle.command`
- `./export_autosimlab_core_image.command`
- `./restore_machine_bundle.command --bundle <archive.tar.gz.enc>`
- `./restore_machine_bundle.command --bundle <archive.tar.gz.enc> --image-archive <autosimlab-core-local.tar.gz>`
- `./restore_machine_bundle.command --bundle <archive.tar.gz.enc> --skip-rebuild`
- `HTTP_PROXY=<http_proxy> HTTPS_PROXY=<https_proxy> ALL_PROXY=<all_proxy> ./restore_machine_bundle.command --bundle <archive.tar.gz.enc>`
- `./deploy_mac.command --config-archive <archive.tar.gz> --install-worker --worker-interval <seconds> --run-doctor`
- `./deploy_mac.command --install-worker --run-doctor`
- `./update_mac.command --config-archive <archive.tar.gz> --skip-pull --run-doctor --restart-worker`
- `./update_mac.command --run-doctor --restart-worker`
- `./Stop AutoSimLab.command`

## Verification

- `python3 -m pytest -q`
- `python3 -m pytest -q tests/test_cp2k_policy.py tests/test_cp2k_preparation.py tests/test_cp2k_render.py`
- `python3 -m pytest -q tests/test_cp2k_launcher.py tests/test_cp2k_restart.py tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_from_cif tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_supports_builder_selection tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_returns_workflow_plan_metadata tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_supports_nose_thermostat tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_supports_nve_task`
- `TODO`: no repo-local lint or typecheck command is configured in `pyproject.toml` yet; add it here once one is standardized.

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
- `src/autosimlab/monitoring.py`
  - monitor schema registry, override persistence, target coverage, and task auto-detection helpers
- `src/autosimlab/container_deploy.py`
  - container asset generation, compose orchestration, smoke tests, and session watcher helpers
- `src/autosimlab/cp2k/`
  - spec-driven CP2K pack loading, render/preparation, launcher, monitor, restart, and analysis
- `src/autosimlab/cli.py`
  - main CLI entry module
- `src/autosimlab/network_cli.py`
  - network helper CLI entry module
- `autosimlab_cp2k_codex_pack/`
  - in-repo CP2K task contract pack
  - catalog, task specs, templates, parser contracts, and developer docs live here
- `autosimlab_cp2k_codex_pack/catalog/input_builder_matrix.yaml`
  - CP2K builder matrix for system profiles, task blueprints, patches, recipes, and support status
- `docs/CP2K_BUILDER_MAPPING_V1_DRAFT.md`
  - working draft for the builder-layer mapping between frontend intent, contract families, and concrete canonical `task_id`
- `src/netbroker/`
  - compatibility import layer only; keep it thin
- `config/net/`
  - operator-edited sample config
- `launchd/io.autosimlab.worker.plist`
  - local macOS worker deployment example
- `Dockerfile`
  - container image for the AutoSimLab core service
- `compose.yaml`
  - project-level container deployment skeleton for core / worker / router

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
  - `~/Library/Application Support/autosimlab/runs/<run_id>/...`
  - `~/Library/Application Support/autosimlab/imported_runs/<run_id>/...`
- Env override:
  - set `AUTOSIMLAB_DATA_ROOT` to move the whole runtime root elsewhere
  - container deployments still use `/var/lib/autosimlab` inside the container, but now commonly bind-mount the host app data root there by default
- Recommended host-side persistence:
  - keep real config under `~/Library/Application Support/autosimlab/config/net`
  - keep runtime data under `~/Library/Application Support/autosimlab`
  - let containers bind-mount that host app data root instead of relying on opaque Docker named volumes for primary run data
- Current app support config paths:
  - `~/Library/Application Support/autosimlab/config/net/profiles.yaml`
  - `~/Library/Application Support/autosimlab/config/net/targets.yaml`
  - `~/Library/Application Support/autosimlab/config/net/monitoring.yaml`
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
- If you change CP2K retry / restart behavior:
  - review `automation.py`, `cp2k/restart.py`, `cp2k/context.py`, `dashboard.py`, and `dashboard_ui.py` together
  - preserve `manifest.submission_history` plus CP2K restart metadata such as `restart_generation`, `resume_mode`, retry source remote dir, selected restart/WFN files, and `manual_input_override`
- If you change CP2K builder / preparation behavior:
  - review `autosimlab_cp2k_codex_pack/catalog/input_builder_matrix.yaml`, `cp2k/models.py`, `cp2k/preparation.py`, `dashboard.py`, and `dashboard_ui.py` together
  - keep builder selection, support-status labels, patch provenance, workflow-plan / output-bundle metadata, and dashboard form wiring consistent
- If you change dashboard behavior:
  - backend contract lives in `dashboard.py`
  - frontend is a single embedded string in `dashboard_ui.py`
- If you touch naming or paths:
  - `autosimlab` is the canonical slug
  - `netbroker` references should only remain in compatibility or legacy migration paths
- If you touch CP2K pack discovery or docs:
  - prefer the in-repo `autosimlab_cp2k_codex_pack/` copy
  - sibling-directory discovery is legacy compatibility only

## CP2K Task Checklist

When the user says "按 checklist 增加某任务" for a CP2K workflow, treat the task as a request to extend the full CP2K chain, not just to add a template file.

Minimum implementation checklist:

- Task definition:
  - add or update the task entry in `autosimlab_cp2k_codex_pack/catalog/task_catalog.yaml`
  - add or update the task spec in `autosimlab_cp2k_codex_pack/task_specs/<task_id>.yaml`
  - add or update the Jinja template in `autosimlab_cp2k_codex_pack/templates/<task_id>.inp.j2`
- Required human confirmation:
  - explicitly list all physically sensitive parameters in `required_human_confirmation`
  - do not silently hard-code those values as if they were universally correct
- Structure / rendering contract:
  - confirm what structural blocks are needed: `CELL`, `COORD`, `KIND`, k-path, supercell, slab vacuum, molecule box, restart lines
  - keep the main output naming contract stable as `{PROJECT}.out`
- Submission / dashboard:
  - ensure the task can be selected or auto-selected from the dashboard CP2K flow
  - if the task participates in the builder layer, update `autosimlab_cp2k_codex_pack/catalog/input_builder_matrix.yaml` and builder resolution tests together
  - update task-intent / material-profile / task-advice heuristics if the new task changes routing expectations
  - if new parameters should be editable in the parameter override UI, add them there deliberately
- Monitoring:
  - define outputs, sentinel files, metrics, continue/warn/stop rules in the task spec
  - add parser work only when an existing parser cannot support the new task
- Restart:
  - decide whether the task is `exact_resume`, `warm_restart_only`, or `rerun_only`
  - make sure the rendered restart behavior matches the task spec, not just a template guess
- Analysis:
  - define whether the task needs tables, plots, summary fields, or no post-analysis
  - wire analysis only as far as the task spec requires
- Tests:
  - add or update at least one golden render test
  - add dashboard / preparation tests if the task affects auto-selection, task intent, material profiling, or preview behavior
  - add automation / monitoring / restart / analysis tests when the task extends those layers
- Documentation:
  - if the task introduces a new routing or operator assumption, update `README.md` or `docs/CP2K_DEVELOPER_GUIDE.md` as needed

## CP2K Task Intake

When the user asks to add a new CP2K task and does not provide full details, follow this interaction rule:

- First, inspect the existing CP2K pack, nearby tasks, templates, parsers, and tests to infer as much as possible.
- Do not ask broad open-ended questions if the answer can be inferred from:
  - nearby task specs
  - nearby templates
  - the task family already established in the pack
  - sample input/output files already in the repo or provided by the user
- Ask follow-up questions only for blocked scientific choices that cannot be recovered locally.

If follow-up is required, ask only for the missing items, preferably as a short list:

- the intended task goal
  - example: relax / cell_opt / static / band / dos / aimd / vibration
- one sample input or output file if parser / monitor behavior is unclear
- any must-have output artifacts or plots
- any special restart expectation
- any special physics constraint
  - example: metallic smearing, slab vacuum, f-element treatment, DFT+U, spin handling

Default expectation for this repo:

- If the request is clear enough, proceed without asking and implement the chain end-to-end.
- If a specific physics choice would materially change the task design, pause and ask only for that choice.

## Testing Expectations

- Main suite:
  - `pytest -q`
- High-signal targeted runs:
  - `python3 -m pytest -q tests/test_cp2k_policy.py tests/test_cp2k_preparation.py tests/test_cp2k_render.py`
  - `python3 -m pytest -q tests/test_cp2k_launcher.py tests/test_cp2k_restart.py`
  - `python3 -m pytest -q tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_from_cif tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_supports_builder_selection tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_returns_workflow_plan_metadata tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_supports_nose_thermostat tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_supports_nve_task`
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
