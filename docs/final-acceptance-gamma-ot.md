# Final Acceptance: Gamma/OT Follow-up

## Summary
- Result: the follow-up is functionally closed on the main chain `upload CIF -> preview -> PolicyOutput -> renderer/UI -> input.inp`.
- Canonical `task_id` names are unchanged, but bulk `static` / `relax` auto-routing now maps from an explicit `route_decision` instead of only from coarse task-name or material-profile heuristics.
- Preview, `PolicyOutput`, dashboard payloads, and the web UI now expose route-level fields and structured validations for Gamma/OT risk cases.
- Full test suite passed during final acceptance: `344 passed, 24 warnings`.
- Release recommendation: `yes`, with a short manual web verification pass before relying on it for user-facing rollout.

## Acceptance Against Requested Criteria

### A. Architecture
1. Gamma/OT core criteria are no longer only implicit in task naming.
   - Explicit route computation now lives in [src/autosimlab/cp2k/policy/engine.py](/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/engine.py) via `build_route_decision()`.
2. Preview and `PolicyOutput` both contain explicit route fields.
   - `PolicyOutput.route_decision` in [policy/models.py](/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/models.py)
   - `Cp2kTaskPreview.route_decision` in [preparation.py](/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/preparation.py)
3. UI no longer guesses Gamma/OT from task name.
   - Web UI reads `policy_output.route_decision` and `policy_output.validations` in [dashboard_ui.py](/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard_ui.py).
   - Renderer does not compute route logic; it still consumes resolved `task_id` plus `policy_output`.
4. Canonical `task_id` remains, but direct/builder mapping now uses explicit route output for the affected workflow families.

### B. Behavior
1. `natoms` no longer decides Gamma or OT by itself.
   - `natoms` can still influence `large_cell`, but Gamma-like routing additionally requires `estimated_kmesh == 1 x 1 x 1`.
2. A periodic small-ish bulk cell does not auto-fall into Gamma-only just because it has about 30 atoms.
3. `metallic_risk=true` does not default to OT-like SCF routing.
4. `sampling_mode` and `scf_route` both expose readable `route_reasoning`.

### C. UI
1. The page shows `Sampling Decision`.
2. The page shows `SCF Route Decision`.
3. The page shows `Structured Validations`.
4. Parameter provenance, route decision, validations, and rendered input all remain tied to the same preview / `PolicyOutput` payload.

### D. Tests
- Related subset used during development:
  - `pytest tests/test_cp2k_preparation.py tests/test_cp2k_policy.py tests/test_dashboard.py::test_render_dashboard_html_includes_mobile_focus_controls tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_from_cif -q`
  - Passed
- Final acceptance run:
  - `pytest -q`
  - Result: `344 passed, 24 warnings`
- Warnings were environment/library warnings from `spglib`, not route-regression failures.

## Changed Files Summary
- [src/autosimlab/cp2k/policy/models.py](/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/models.py)
  - Added `PolicyOutput.route_decision`
- [src/autosimlab/cp2k/policy/engine.py](/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/engine.py)
  - Added explicit route computation
  - Added route validations
  - Mirrored route data into `legacy_summary`
- [src/autosimlab/cp2k/policy/__init__.py](/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/__init__.py)
  - Exported route helper
- [src/autosimlab/cp2k/preparation.py](/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/preparation.py)
  - Added preview route field
  - Mapped direct/builder route to existing canonical `task_id`
  - Threaded route data into summaries
- [src/autosimlab/dashboard.py](/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard.py)
  - Exposed top-level `route_decision` in preview payload
- [src/autosimlab/dashboard_ui.py](/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard_ui.py)
  - Added route-focused UI groups and structured validation display
  - Reads route/validation from `policy_output`
- [tests/test_cp2k_preparation.py](/Users/chenn/Document2/autosimlab/tests/test_cp2k_preparation.py)
  - Added route decision and route validation coverage
- [tests/test_cp2k_policy.py](/Users/chenn/Document2/autosimlab/tests/test_cp2k_policy.py)
  - Added `PolicyOutput.route_decision` coverage
- [tests/test_dashboard.py](/Users/chenn/Document2/autosimlab/tests/test_dashboard.py)
  - Added dashboard payload and UI-string coverage for route display

## Explicit Route Fields Now Present
- `sampling_mode`
- `estimated_kmesh`
- `scf_route`
- `metallicity_confidence`
- `route_reasoning`
- `route_inputs`

These are available in:
- `preview.route_decision`
- `preview.policy_output.route_decision`
- `preview.recommended_params_summary.route_decision`
- `preview.policy_output.legacy_summary.route_decision`

## New Structured Validation Codes
- `route.sampling.gamma_bulk_mesh.warn`
  - A Gamma-oriented resolved task is still selected for a 3D periodic bulk structure even though the estimated explicit-k mesh is larger than `1 x 1 x 1`.
- `route.scf.ot_with_metallic_risk.require`
  - The structure has metallic-risk signals, but the resolved task/input path is still OT-oriented.
- `route.sampling.topology_explicit_k.require`
  - Slab/interface/liquid-like topology recommends explicit-k treatment, but the resolved task remains Gamma-oriented.

## Remaining Risks
- Parameter override cards still display from `preview.parameter_values` first, rather than strictly from `policy_output.parameters`. The data is still preview-synchronous, but this is the main remaining “UI only consumes PolicyOutput” debt.
- The old preview grid still shows task-centric hints such as `Applicability gamma_only/metal_ok`, which can overlap with the new explicit route sections.
- Route validations are intentionally advisory/constraint-oriented. They do not rewrite canonical `task_id`, and they are not hard submission blockers unless future policy changes promote them.
- `large_cell` is still upstream heuristic input. Gamma routing no longer follows it blindly, but the heuristic itself still exists and may merit future refinement.

## Manual Web Verification Conditions
- The codebase is ready for manual browser verification now.
- Dashboard preview payloads include the route fields, UI route sections are rendered, and the full automated suite passed.

## Exact Manual Web Verification Checklist
1. Open the dashboard submit flow and navigate to the CP2K CIF preview form.
2. Upload a compact periodic bulk CIF with about 30 atoms, keep task selection on `Auto`, click `从 CIF 生成 inp 预览`.
   - Expect `Sampling Decision` to show `explicit_k_like`
   - Expect `Estimated K Mesh` to be larger than `1 x 1 x 1`
   - Expect resolved task to be `geo_opt_crystal_kpoints`, not `geo_opt_periodic_gamma_ot`
3. Reuse the same compact bulk CIF, but manually select `geo_opt_periodic_gamma_ot`, regenerate preview.
   - Expect `Structured Validations` to include `route.sampling.gamma_bulk_mesh.warn`
   - Expect `input.inp` to remain the manually chosen gamma task
   - Expect the page to clearly show that Gamma is not the neutral recommendation
4. Upload a metallic-risk CIF such as FeO and keep task selection on `Auto`, regenerate preview.
   - Expect `SCF Route Decision` to show `diag_smearing_like`
   - Expect no OT-like recommendation
5. Reuse the metallic-risk CIF, but manually select `geo_opt_periodic_gamma_ot`, regenerate preview.
   - Expect `Structured Validations` to include `route.scf.ot_with_metallic_risk.require`
6. Upload a slab CIF with a clear non-periodic axis and manually select a bulk gamma task, regenerate preview.
   - Expect `Sampling Decision` to remain explicit-k oriented
   - Expect `Estimated K Mesh` to keep the non-periodic axis at `1`
   - Expect `Structured Validations` to include `route.sampling.topology_explicit_k.require`
7. Upload a truly huge insulating bulk CIF and keep task selection on `Auto`, regenerate preview.
   - Expect `Sampling Decision` to show `gamma_like`
   - Expect `SCF Route Decision` to show `ot_like`
   - Expect no route-risk validation for that normal case

## Highest-Value First 5 Web Scenarios
1. Compact periodic bulk with about 30 atoms on `Auto`
2. Same compact bulk forced to `geo_opt_periodic_gamma_ot`
3. Metallic-risk FeO-like CIF on `Auto`
4. Metallic-risk FeO-like CIF forced to `geo_opt_periodic_gamma_ot`
5. Slab CIF forced to a bulk gamma task

## Release Recommendation
- Recommendation: `yes`
- Rationale:
  - Explicit route data is present end-to-end
  - UI reads route and validation from policy output instead of guessing from task name
  - High-risk mismatches now emit structured validations
  - Full test suite passed
- Suggested release posture:
  - Ship after a short manual web verification pass using the 5 scenarios above
