# Final Acceptance P5

## Scope
- This document records final acceptance for the P1-P5 CP2K policy/render/UI migration.
- Goal checked here:
  - policy layer is the parameter decision source
  - renderer is translation-only
  - UI consumes `PolicyOutput` rather than recomputing parameter origins or validations

## Changed Files Summary

### Policy layer
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/models.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/registry.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/engine.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/compat.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/__init__.py`

### CP2K integration
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/preparation.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/rendering.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/context.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/__init__.py`

### Dashboard / UI integration
- `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard_ui.py`

### Tests / fixtures
- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_policy.py`
- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_preparation.py`
- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_render.py`
- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_launcher.py`
- `/Users/chenn/Document2/autosimlab/tests/test_dashboard.py`
- `/Users/chenn/Document2/autosimlab/tests/test_automation.py`
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/render_contexts/aimd_nvt_gamma.yaml`
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/render_contexts/geo_opt_periodic_gamma_ot.yaml`
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/render_contexts/band_structure_kpath.yaml`
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/render_contexts/pdos_gamma_supercell.yaml`

### Migration docs
- `/Users/chenn/Document2/autosimlab/docs/codex-handoff-p4-to-p5.md`
- `/Users/chenn/Document2/autosimlab/docs/final-acceptance-p5.md`

## Architecture Acceptance

### A1. canonical task_id semantics unchanged
- Status: pass
- Evidence:
  - `preview_from_builder()` still takes `assembly.resolved_task_id` from the existing builder resolution path and then forwards that into preview/render, rather than inventing a new task identity layer.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/preparation.py:202-235`
  - `preview_from_cif()` still resolves `selected_task_id` through the existing task-selection path and then passes it downstream unchanged.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/preparation.py:329-337`

### A2. task mapping not rewritten
- Status: pass
- Evidence:
  - Existing mapping entrypoints remain `resolve_builder_selection()` and `build_workflow_plan()`.
  - Policy consumes `task_id` as input; it does not own task resolution.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/preparation.py:202`, `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/preparation.py:366`, `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/preparation.py:1375`, `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/preparation.py:1646`

### A3. required policy concepts exist
- Status: pass
- Evidence:
  - `PolicyInput`: `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/models.py:111`
  - `PolicyOutput`: `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/models.py:151`
  - `ProvenanceEntry`: `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/models.py:56`
  - `Validation`: `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/models.py:78`
  - parameter registry: `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/registry.py:29`

### A4. renderer no longer owns parameter decision logic
- Status: pass
- Evidence:
  - `Cp2kRenderService.build_context()` reads `policy_output` and translates it into template context.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/rendering.py:17-44`
  - `_policy_render_params()` only copies `render_payload` / `parameters` from `PolicyOutput`.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/rendering.py:107-121`
  - Legacy bundle inference for band/PDOS has been removed; `_analysis_print_block()` now only translates bundle settings already present in `PolicyOutput`.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/rendering.py:132-180`

### A5. unstructured warning strings migrated to structured validations
- Status: pass
- Evidence:
  - `Validation` now carries `kind / condition / scenarios`.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/models.py:78-108`
  - Policy engine emits structured motion validations.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/engine.py:536-748`
  - `warningLines` style helper names do not appear in runtime source anymore; only a historical docs mention remains.
  - Search result: only `/Users/chenn/Document2/autosimlab/docs/codex-handoff-p3-to-p4.md:126`

## Renderer Acceptance

### B1. assembledCode or equivalent render entry no longer calls old business helpers
- Status: pass
- Evidence:
  - No runtime symbol matches for `assembledCode`, `baseMgrid`, `qsBlock`, `scfBlock`, `printBlock`, `taskTopLevel`, `warningLines` in `src/`.
  - Equivalent render entry is `Cp2kRenderService.build_context()` + `render()`.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/rendering.py:17-76`

### B2. migrated helpers no longer carry core decision logic
- Status: pass
- Evidence:
  - The named helper family is absent from runtime source.
  - Remaining decisions live in `policy/engine.py`, not renderer.

### B3. generated input.inp comes from one decision chain
- Status: pass with small compatibility note
- Main preview / dashboard flow:
  - preview builds `PolicyOutput`
  - dashboard submit/export carries `policy_output`
  - renderer consumes `policy_output`
- Evidence:
  - preview payload exposes `policy_output`: `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard.py:892`
  - submit/export forward `policy_output`: `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard.py:1304-1305`, `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard.py:1420-1421`
  - renderer consumes the same object: `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/rendering.py:25-37`, `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/rendering.py:107-121`
- Compatibility note:
  - `dashboard.py::_normalize_cp2k_submission_context()` still supports a flat-context submit/export API shape.
  - That path is policy-backed because it fills from policy service defaults, but it is not the preferred `PolicyOutput`-first path.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard.py:1005-1040`

## UI Acceptance

### C1. parameter cards use PolicyOutput provenance
- Status: pass
- Evidence:
  - `cp2kPolicyProvenance(preview)` reads `preview.policy_output.provenance`.
  - `cp2kParameterSourceText()` reads that provenance directly.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard_ui.py:7256-7270`

### C2. warnings / checks use PolicyOutput validations
- Status: pass
- Evidence:
  - `cp2kPolicyValidations(preview)` now reads only `preview.policy_output.validations`.
  - Policy summary renders a `Validations` group from that data.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard_ui.py:7263-7266`, `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard_ui.py:7349-7407`

### C3. parameter cards / warnings / final input stay on one decision chain
- Status: pass on the main preview path
- Evidence:
  - UI submit/export posts `state.cp2kPreviewPayload.policy_output`.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard_ui.py:7785`, `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard_ui.py:7829`
  - Renderer uses the same `policy_output` to build `input.inp`.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard.py:1304-1305`, `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard.py:1420-1421`

### C4. no large UI business if/else to decide scientific parameters
- Status: pass
- Evidence:
  - UI references for `CUTOFF_RY`, `EPS_SCF`, `ADDED_MOS`, `TIMESTEP_FS`, `MAX_GEO_ITER` are metadata labels, parser regexes, and display rows, not decision logic.
  - See `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard_ui.py:2878-2939`, `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard_ui.py:7357-7398`

## Testing Acceptance

### Available repo commands
- `python3 -m pytest -q`
- `python3 -m compileall src tests`

### Lint / typecheck
- No repo-local lint command is configured in `pyproject.toml`.
- No repo-local typecheck command is configured in `pyproject.toml`.

### Test results
- `python3 -m pytest -q`
  - result: `336 passed, 24 warnings`
- `python3 -m compileall src tests`
  - result: passed
- lint
  - not configured
- typecheck
  - not configured

### Automated coverage already present
- policy model / provenance / motion validations
- preparation preview from CIF / builder / patch / workflow combinations
- renderer band / PDOS bundle translation from `PolicyOutput`
- dashboard preview / submit / export CP2K spec service paths
- task catalog payload no longer supplying non-policy-backed context templates

### Manual web verification still recommended
- Browser-side rendering is not covered by full end-to-end UI automation.
- Manual confirmation is still useful for:
  - switching task / builder patch / workflow goal in the actual page
  - visually confirming parameter source rows
  - visually confirming validation cards
  - confirming textarea/input state transitions after preview and submit/export actions

## Remaining Risks
- `dashboard.py::_normalize_cp2k_submission_context()` still preserves a flat-context compatibility path.
  - It is policy-backed, but not as strict as the preview `PolicyOutput` path.
  - Risk level: low
- UI parameter edit controls still seed editable values from `preview.parameter_values`.
  - These values are backend-produced and consistent with preview, but they are a payload mirror beside `policy_output.parameters`.
  - Risk level: low
- `recommended_params_summary` still exists in backend payloads for compatibility and tests, even though the UI summary path no longer reads it.
  - Risk level: low

## UI Integration Status
- integrated

## Manual Web Verification Checklist
- Open dashboard on a target with CP2K enabled.
- Select a CP2K task without preview.
  - Confirm the context textarea is not prefilled with a synthetic default context template.
- Upload a CIF and generate preview.
  - Confirm parameter source rows appear and are populated.
  - Confirm validation rows appear from the preview result.
  - Confirm rendered `input.inp` is present.
- Change a task.
  - Regenerate preview and confirm parameter sources, validations, and `input.inp` all change together.
- Apply a builder patch such as `tight_mgrid` or `csvr_fast`.
  - Regenerate preview and confirm source/provenance changes are reflected in the parameter source display.
- Set a workflow goal such as `dos_pdos` or `band_path`.
  - Regenerate preview and confirm validations / analysis bundle behavior update consistently with `input.inp`.
- For `aimd_nvt_gamma`, override `THERMOSTAT_TYPE=NOSE`.
  - Confirm parameter cards and rendered input both show the Nose controls path.
- Submit and export from preview.
  - Confirm the resulting `input.inp` still matches the previewed one unless an intentional manual edit was supplied.

## Release Recommendation
- yes
- Reason:
  - architecture acceptance points pass
  - renderer acceptance points pass
  - UI acceptance points pass on the preview/main dashboard path
  - full automated suite passes
  - remaining risks are low-severity compatibility paths rather than conflicting decision sources
