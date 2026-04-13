# CP2K Builder Mapping V1 Draft

Status: working draft for the CP2K builder mapping layer only.

This document freezes the current consensus before parameter-policy work:

- `task_blueprint` is the user-facing intent layer.
- `abstract_contract_family` is the builder/runtime semantic layer.
- `concrete_canonical_task_id` is the current repo implementation layer.

The main rule is:

> Make the task matrix bigger, keep concrete canonical `task_id` smaller.

## Scope

This draft only covers:

- frontend intent modeling
- CIF-derived structure/profile modeling
- mapping to runtime contract families
- binding to existing concrete canonical `task_id`
- support status and guardrails

This draft does not yet cover:

- parameter recommendation tables
- render-context parameter provenance
- final output-bundle policy tables

## Layering

```yaml
mapping_pipeline:
  - frontend_inputs:
      - motherboard
      - task_blueprint
      - patch_ids
      - recipe_id
      - previous_task_blueprint
      - downstream_goal
      - cif
  - recipe_expansion
  - derive_profile:
      output: DerivedProfile
  - resolve_family:
      output: abstract_contract_family
  - resolve_modes:
      output:
        - structural_contract_mode
        - sampling_contract_mode
        - electronic_route
  - bind_concrete:
      output:
        - concrete_canonical_task_id
        - support_status
        - warnings
        - alternatives
```

## Support Status

```yaml
support_status:
  supported_now:
    meaning: current repo has a matching concrete runtime contract
    preview: true
    submit: true
  compat_reuse:
    meaning: current repo can reuse a legacy concrete key, but naming or scope is narrower than the new semantic family
    preview: true
    submit: true
    ui_warning: true
  planned_future:
    meaning: the semantic family is valid, but current repo has no safe concrete runtime key
    preview: true
    submit: false
  invalid_combo:
    meaning: the requested combination is not semantically valid and must not be auto-rewritten into another task
    preview: true
    submit: false
```

## Frontend Enums

```yaml
motherboard:
  - molecule_cluster
  - bulk_3d_nonmetal
  - bulk_3d_metal
  - slab_nonmetal
  - slab_metal
  - interface_nonmetal
  - interface_metal
  - liquid_amorphous

task_blueprint:
  - energy
  - energy_force
  - geo_opt
  - cell_opt_bulk
  - cell_opt_slab
  - md_nve
  - md_nvt
  - md_npt_i
  - md_npt_f
  - vib
  - dos_pdos
  - band_path
  - charges_cubes
  - mo_molden

patch_ids:
  - tight_mgrid
  - d3bj
  - d4
  - dipole
  - fixed_atoms
  - spin_uks
  - restart_wfn
  - extra_virtuals
  - charges_patch
  - cubes
  - csvr_fast
  - keep_symmetry
```

## Derived Profile

```yaml
DerivedProfile:
  formula: string
  natoms: int
  periodic_from_cif: none|xyz|unknown
  recommended_periodicity: none|xy|xyz
  slab_like: bool
  vacuum_axis: x|y|z|ambiguous|null
  interface_like: bool
  large_cell: bool
  system_profile:
    molecule_0d|bulk_3d_nonmetal|bulk_3d_metal|slab_nonmetal|slab_metal|
    interface_nonmetal|interface_metal|liquid_amorphous|unknown
  material_profile_compat:
    - molecule_isolated
    - slab_2d
    - bulk_small_cell_crystal
    - bulk_large_cell_supercell
    - metallic_risk
    - f_element_correlated
  electronic_risk_profile:
    metallic_risk: low|possible|high|declared_metal
    f_element_correlated: none|possible|declared
  reasons:
    - code: string
      source: cif_fact|frontend_hint|inference|compat_projection
      message: string
```

Repo-specific requirement:

- `recommended_periodicity` must preserve `xy`.
- `material_profile_compat` must preserve `metallic_risk` and `f_element_correlated`.

## Blueprint Registry

```yaml
task_blueprint_registry:
  energy:
    role: source
    family: static_single_point

  energy_force:
    role: source
    family: static_single_point
    default_support: compat_reuse
    note: existing periodic static concrete tasks already emit final forces.dat

  geo_opt:
    role: source
    family: geometry_optimization

  cell_opt_bulk:
    role: source
    family: cell_optimization

  cell_opt_slab:
    role: source
    family: cell_optimization
    default_support: planned_future

  md_nve:
    role: source
    family: molecular_dynamics_nve

  md_nvt:
    role: source
    family: molecular_dynamics_nvt

  md_npt_i:
    role: source
    family: molecular_dynamics_npt_i

  md_npt_f:
    role: source
    family: molecular_dynamics_npt_f
    default_support: planned_future

  vib:
    role: sink
    family: vibrational_analysis

  dos_pdos:
    role: sink
    family: dos_pdos

  band_path:
    role: sink
    family: band_path

  charges_cubes:
    role: analysis_bundle
    family: charges_cubes_bundle
    execution_model: bridge_static_plus_bundle

  mo_molden:
    role: analysis_bundle
    family: mo_molden_bundle
    execution_model: bridge_static_plus_bundle
```

## Abstract Contract Families

```yaml
abstract_contract_family:
  - static_single_point
  - geometry_optimization
  - cell_optimization
  - molecular_dynamics_nve
  - molecular_dynamics_nvt
  - molecular_dynamics_npt_i
  - molecular_dynamics_npt_f
  - vibrational_analysis
  - dos_pdos
  - band_path
  - charges_cubes_bundle
  - mo_molden_bundle

resolver_axes:
  structural_contract_mode:
    - nonperiodic
    - bulk_periodic
    - slab_xy_periodic
  sampling_contract_mode:
    - none
    - gamma
    - kspace
  electronic_route:
    - nonmetal_route
    - metal_route
```

## Family To Concrete Alias

```yaml
family_to_concrete_alias:
  static_single_point:
    bulk_periodic:
      gamma_nonmetal: sp_periodic_gamma_ot
      kspace_nonmetal: sp_periodic_kpoints_smearing
      kspace_metal: sp_periodic_kpoints_smearing
    slab_xy_periodic:
      gamma_nonmetal: sp_periodic_gamma_ot
      kspace_nonmetal: sp_periodic_kpoints_smearing
      kspace_metal: sp_periodic_kpoints_smearing

  geometry_optimization:
    bulk_periodic:
      gamma_nonmetal: geo_opt_periodic_gamma_ot
      kspace_nonmetal: geo_opt_crystal_kpoints
    slab_xy_periodic:
      any_route: geo_opt_slab_xy

  cell_optimization:
    bulk_periodic:
      gamma_nonmetal: cell_opt_crystal_kpoints
      kspace_nonmetal: cell_opt_crystal_kpoints

  molecular_dynamics_nve:
    periodic_gamma_nonmetal: aimd_nve_gamma

  molecular_dynamics_nvt:
    periodic_gamma_nonmetal: aimd_nvt_gamma

  molecular_dynamics_npt_i:
    bulk_periodic_gamma_nonmetal: aimd_npt_i_gamma

  vibrational_analysis:
    nonperiodic: vibrational_analysis_molecule

  dos_pdos:
    periodic_gamma_nonmetal: pdos_gamma_supercell

  band_path:
    ordered_periodic: band_structure_kpath
```

Important note:

- The alias layer is semantic.
- It does not claim every alias target is a perfect generic contract.
- It only records the current repo binding point.

## Resolution Rules

```yaml
resolution_rules:
  recipe_expansion:
    rule: recipe_id expands into explicit motherboard/task_blueprint/patch_ids
    note: resolve reads expanded fields, not recipe name

  mode_derivation:
    structural_contract_mode:
      - when: recommended_periodicity == none
        value: nonperiodic
      - when: recommended_periodicity == xy and vacuum_axis in [x, y, z]
        value: slab_xy_periodic
      - when: recommended_periodicity == xyz
        value: bulk_periodic
    electronic_route:
      - when: motherboard in [bulk_3d_metal, slab_metal, interface_metal]
        value: metal_route
      - when: electronic_risk_profile.metallic_risk in [high, declared_metal]
        value: metal_route
      - when: otherwise
        value: nonmetal_route
    sampling_contract_mode:
      - when: structural_contract_mode == nonperiodic
        value: none
      - when: electronic_route == metal_route
        value: kspace
      - when: structural_contract_mode in [bulk_periodic, slab_xy_periodic] and large_cell == false
        value: kspace
      - when: structural_contract_mode in [bulk_periodic, slab_xy_periodic] and large_cell == true and electronic_route == nonmetal_route
        value: gamma
```

## Support Matrix V1

This section is the actionable part for implementation.

### Static Source

```yaml
matrix_v1:
  energy:
    molecule_cluster:
      status: planned_future
    bulk_3d_nonmetal:
      resolution:
        gamma: sp_periodic_gamma_ot
        kspace: sp_periodic_kpoints_smearing
      status: supported_now
    bulk_3d_metal:
      resolution: sp_periodic_kpoints_smearing
      status: supported_now
    slab_nonmetal:
      resolution:
        gamma: sp_periodic_gamma_ot
        kspace: sp_periodic_kpoints_smearing
      status: compat_reuse
    slab_metal:
      resolution: sp_periodic_kpoints_smearing
      status: compat_reuse
    interface_nonmetal:
      resolution:
        gamma: sp_periodic_gamma_ot
        kspace: sp_periodic_kpoints_smearing
      status: compat_reuse
    interface_metal:
      resolution: sp_periodic_kpoints_smearing
      status: compat_reuse
    liquid_amorphous:
      resolution: sp_periodic_gamma_ot
      status: compat_reuse

  energy_force:
    molecule_cluster:
      status: planned_future
    periodic_default:
      bridge_family: static_single_point
      status: compat_reuse
      note: existing periodic static concrete tasks already emit final forces.dat
```

### Geometry Optimization

```yaml
matrix_v1_geo:
  geo_opt:
    molecule_cluster:
      status: planned_future
    bulk_3d_nonmetal:
      resolution:
        gamma: geo_opt_periodic_gamma_ot
        kspace: geo_opt_crystal_kpoints
      status: supported_now
    bulk_3d_metal:
      status: planned_future
      note: current builder matrix marks this planned; do not force-map to bulk gamma or bulk kspace geo-opt
    slab_nonmetal:
      resolution: geo_opt_slab_xy
      status: supported_now
    slab_metal:
      resolution: geo_opt_slab_xy
      status: supported_now
    interface_nonmetal:
      resolution:
        slab_like: geo_opt_slab_xy
        non_slab_large_cell: geo_opt_periodic_gamma_ot
      status: compat_reuse
    interface_metal:
      status: planned_future
    liquid_amorphous:
      status: planned_future
```

### Cell Optimization

```yaml
matrix_v1_cell_opt:
  cell_opt_bulk:
    bulk_3d_nonmetal:
      resolution:
        gamma: cell_opt_crystal_kpoints
        kspace: cell_opt_crystal_kpoints
      status:
        gamma: compat_reuse
        kspace: supported_now
    bulk_3d_metal:
      status: planned_future
    liquid_amorphous:
      resolution: cell_opt_crystal_kpoints
      status: compat_reuse
    slab_nonmetal: {status: invalid_combo}
    slab_metal: {status: invalid_combo}
    interface_nonmetal: {status: invalid_combo}
    interface_metal: {status: invalid_combo}
    molecule_cluster: {status: invalid_combo}

  cell_opt_slab:
    slab_nonmetal: {status: planned_future}
    slab_metal: {status: planned_future}
    interface_nonmetal: {status: planned_future}
    interface_metal: {status: planned_future}
    bulk_3d_nonmetal: {status: invalid_combo}
    bulk_3d_metal: {status: invalid_combo}
    liquid_amorphous: {status: invalid_combo}
    molecule_cluster: {status: invalid_combo}
```

### Molecular Dynamics

```yaml
matrix_v1_md:
  md_nve:
    bulk_3d_nonmetal:
      resolution: aimd_nve_gamma
      status: supported_now
    slab_nonmetal:
      resolution: aimd_nve_gamma
      status: compat_reuse
    interface_nonmetal:
      resolution: aimd_nve_gamma
      status: supported_now
    liquid_amorphous:
      resolution: aimd_nve_gamma
      status: supported_now
    bulk_3d_metal: {status: planned_future}
    slab_metal: {status: planned_future}
    interface_metal: {status: planned_future}
    molecule_cluster: {status: planned_future}

  md_nvt:
    bulk_3d_nonmetal:
      resolution: aimd_nvt_gamma
      status: supported_now
    slab_nonmetal:
      resolution: aimd_nvt_gamma
      status: compat_reuse
    interface_nonmetal:
      resolution: aimd_nvt_gamma
      status: supported_now
    liquid_amorphous:
      resolution: aimd_nvt_gamma
      status: supported_now
    bulk_3d_metal: {status: planned_future}
    slab_metal: {status: planned_future}
    interface_metal: {status: planned_future}
    molecule_cluster: {status: planned_future}

  md_npt_i:
    bulk_3d_nonmetal:
      resolution: aimd_npt_i_gamma
      status: supported_now
    liquid_amorphous:
      resolution: aimd_npt_i_gamma
      status: supported_now
    bulk_3d_metal: {status: planned_future}
    slab_nonmetal: {status: invalid_combo}
    slab_metal: {status: invalid_combo}
    interface_nonmetal: {status: invalid_combo}
    interface_metal: {status: invalid_combo}
    molecule_cluster: {status: invalid_combo}

  md_npt_f:
    bulk_3d_nonmetal: {status: planned_future}
    bulk_3d_metal: {status: planned_future}
    liquid_amorphous: {status: planned_future}
    slab_nonmetal: {status: invalid_combo}
    slab_metal: {status: invalid_combo}
    interface_nonmetal: {status: invalid_combo}
    interface_metal: {status: invalid_combo}
    molecule_cluster: {status: invalid_combo}
```

### Sink Tasks And Analysis Bundles

```yaml
matrix_v1_sink:
  vib:
    molecule_cluster:
      resolution: vibrational_analysis_molecule
      status: supported_now
    bulk_3d_nonmetal: {status: planned_future}
    bulk_3d_metal: {status: planned_future}
    slab_nonmetal: {status: planned_future}
    slab_metal: {status: planned_future}
    interface_nonmetal: {status: invalid_combo}
    interface_metal: {status: invalid_combo}
    liquid_amorphous: {status: invalid_combo}

  dos_pdos:
    bulk_3d_nonmetal:
      when_gamma_like:
        resolution: pdos_gamma_supercell
        status: supported_now
      when_explicit_k_or_small_cell:
        status: planned_future
    liquid_amorphous:
      when_gamma_like:
        resolution: pdos_gamma_supercell
        status: supported_now
    bulk_3d_metal: {status: planned_future}
    slab_nonmetal: {status: planned_future}
    slab_metal: {status: planned_future}
    interface_nonmetal: {status: planned_future}
    interface_metal: {status: planned_future}
    molecule_cluster: {status: planned_future}

  band_path:
    bulk_3d_nonmetal:
      resolution: band_structure_kpath
      status: supported_now
    bulk_3d_metal:
      resolution: band_structure_kpath
      status: supported_now
    slab_nonmetal:
      resolution: band_structure_kpath
      status: supported_now
    slab_metal:
      resolution: band_structure_kpath
      status: supported_now
    interface_nonmetal: {status: compat_reuse}
    interface_metal: {status: compat_reuse}
    liquid_amorphous: {status: invalid_combo}
    molecule_cluster: {status: invalid_combo}

  charges_cubes:
    role: analysis_bundle
    direct_concrete_task_id: null
    execution:
      bridge_family: static_single_point
      bundle_patches:
        - charges_patch
        - cubes
    support:
      molecule_cluster: planned_future
      bulk_3d_nonmetal: planned_future
      bulk_3d_metal: planned_future
      slab_nonmetal: planned_future
      slab_metal: planned_future
      interface_nonmetal: planned_future
      interface_metal: planned_future
      liquid_amorphous: planned_future
    note: bundle semantics are valid now, but patch implementation is still phase-2/planned in the current builder catalog
```

## Auto-Downgrade Guardrails

```yaml
autodowngrade_guardrails:
  forbid_cross_family:
    - energy_force -> energy
    - md_npt_f -> md_npt_i
    - md_npt_i -> md_nvt
    - cell_opt_slab -> cell_opt_bulk
    - vib -> geo_opt
    - dos_pdos -> energy
    - band_path -> dos_pdos

  forbid_cross_structure_mode:
    - nonperiodic -> periodic
    - periodic -> nonperiodic
    - slab_xy_periodic -> bulk_periodic
    - bulk_periodic -> slab_xy_periodic

  forbid_cross_electronic_route:
    - metal_route -> "*_gamma_ot"
    - explicit_k_or_metal_dos -> pdos_gamma_supercell
    - explicit_k_or_metal_md -> aimd_*_gamma

  allowed_auto_decomposition:
    - charges_cubes_bundle -> bridge_static_plus_bundle
    - mo_molden_bundle -> bridge_static_plus_bundle
```

## Future Concrete Task Priorities

```yaml
future_concrete_task_candidates:
  - task_id: cell_opt_slab_xy
    priority: P1
    why: real contract gap; slab cell optimization must not be forced into bulk cell_opt

  - task_id: sp_nonperiodic_ot
    priority: P1
    why: nonperiodic static is a foundational gap for molecule/cluster workflows

  - task_id: geo_opt_nonperiodic_ot
    priority: P1
    why: molecule/cluster geometry optimization is a high-frequency missing contract

  - task_id: aimd_npt_f_periodic
    priority: P2
    why: NPT_F is an ensemble contract gap, not a parameter variant

  - task_id: dos_pdos_periodic_kspace
    priority: P2
    why: explicit-k and metallic DOS should not keep hiding behind gamma-supercell naming

  - task_id: vibrational_analysis_periodic
    priority: P3
    why: periodic vibration/phonon-q0 is a different sink contract from molecular vibration
```

## Coverage Snapshot

This section is the short-form answer to:

> Does every current task-matrix cell already map to an existing concrete canonical `task_id`?

No.

V1 intentionally separates:

- matrix coverage at the intent layer
- semantic runtime-family coverage
- concrete runtime-key coverage

Use the categories below when extending the matrix.

### Supported Now

These blueprint groups already have a direct and acceptable concrete binding in at least one common motherboard lane:

- `energy`
  - core periodic bulk paths are directly covered
- `geo_opt`
  - bulk nonmetal gamma/kspace paths
  - slab nonmetal/metal paths
- `cell_opt_bulk`
  - bulk nonmetal kspace path
- `md_nve`
  - bulk nonmetal gamma path
  - interface nonmetal gamma path
  - liquid/amorphous gamma path
- `md_nvt`
  - bulk nonmetal gamma path
  - interface nonmetal gamma path
  - liquid/amorphous gamma path
- `md_npt_i`
  - bulk nonmetal gamma path
  - liquid/amorphous gamma path
- `vib`
  - nonperiodic molecular path
- `band_path`
  - ordered bulk/slab periodic paths
- `dos_pdos`
  - gamma-like nonmetal bulk/liquid paths

### Compat Reuse

These paths currently work by reusing an existing concrete runtime key whose name or scope is narrower than the new semantic family:

- `energy_force`
  - periodic paths reuse the existing periodic static contracts because current static concrete tasks already emit final force files
- `energy`
  - slab/interface/liquid periodic lanes mostly reuse static concrete keys conservatively
- `geo_opt`
  - interface nonmetal lanes reuse slab or large-cell bulk contracts depending on structure facts
- `cell_opt_bulk`
  - gamma-like bulk nonmetal and liquid/amorphous lanes reuse `cell_opt_crystal_kpoints`
- `md_nve`
  - slab nonmetal gamma lane reuses `aimd_nve_gamma`
- `md_nvt`
  - slab nonmetal gamma lane reuses `aimd_nvt_gamma`
- `band_path`
  - interface lanes currently remain cautious compat reuse rather than standalone support

### Planned Future

These blueprint families are valid at the intent layer, but the repo does not yet have a safe concrete runtime key for them:

- nonperiodic `energy`
- nonperiodic `energy_force`
- nonperiodic `geo_opt`
- `cell_opt_slab`
- most metallic `geo_opt`
- metallic or explicit-k periodic `dos_pdos`
- metallic or explicit-k periodic MD families
- `md_npt_f`
- periodic `vib`
- `charges_cubes` as a standalone current-task contract
- `mo_molden` as a standalone current-task contract

### Invalid Combo

These should stay visible in the matrix, but V1 should not auto-submit them or silently rewrite them:

- `cell_opt_bulk` on slab/interface/nonperiodic structures
- `md_npt_i` on slab/interface/nonperiodic structures
- `md_npt_f` on slab/interface/nonperiodic structures
- `band_path` on nonperiodic molecules
- `band_path` on liquid/amorphous systems
- `vib` on interface/liquid lanes where the intended contract is not meaningful as a default

### Practical Reading Rule

When a future contributor asks "is this matrix cell implemented?", check in this order:

1. Is the blueprint semantically valid for the structure/workflow?
2. Does it already have an `abstract_contract_family`?
3. Does that family bind to an existing `concrete_canonical_task_id`?
4. If not, is this a `compat_reuse`, `planned_future`, or `invalid_combo` case?

Only after that should anyone decide whether a new concrete canonical task is actually needed.

## Matrix Maintenance Rules

Use this checklist whenever a new matrix cell, motherboard, sink task, or workflow bundle is proposed.

### 1. Decide Which Layer Changes

- If the new request is just a new user-facing intent, add or refine `task_blueprint`.
- If the runtime semantics are already covered, extend the mapping to an existing `abstract_contract_family`.
- If only outputs/analysis differ, prefer an analysis bundle or workflow bundle.
- Only add a new `concrete_canonical_task_id` when the runtime contract truly changes.

### 2. Classify The New Cell

Every new matrix cell must be labeled as exactly one of:

- `supported_now`
- `compat_reuse`
- `planned_future`
- `invalid_combo`

Do not leave a new cell as an implicit "maybe".

### 3. Re-check Concrete Contract Criteria

Before adding a new concrete canonical task, verify that at least one of these is true:

- template skeleton is materially different
- restart semantics differ
- monitor/retry semantics differ
- output contract differs
- analysis contract differs
- workflow continuation semantics differ

If none of the above are true, prefer mapping-layer work over new concrete keys.

### 4. Keep Bundle-Type Cells Out Of Current Task Identity

For cells like:

- `charges_cubes`
- `mo_molden`
- future label/export bundles

prefer:

- bridge static stage
- explicit bundle activation
- workflow-plan attachment

instead of giving them a fake standalone current-task identity.

### 5. Update These Artifacts Together

When this matrix changes, contributors should update together:

- this draft
- `task_blueprint_registry` logic in code
- mapping tests
- dashboard preview wording
- future-task candidate list if a gap is newly discovered

## Current Open Questions

These do not block mapping-v1, but they do affect later parameter-policy work:

- whether `interface_nonmetal + band_path` should remain `compat_reuse` or be promoted to `planned_future`
- whether `mo_molden` should be modeled exactly like `charges_cubes` in v1 or stay hidden until the print bundle is implemented
- when to lift `energy_force` from `compat_reuse` to a first-class concrete key

## Not Fully Frozen Yet

This section explains what "not fully frozen yet" means in plain engineering terms.

The mapping layer is already stable enough to support parameter-policy work, but a few boundary decisions may still be adjusted later without changing the main architecture.

### Small Remaining Edge Decisions

- `interface_nonmetal + band_path`
  - currently treated conservatively
  - may later move between `compat_reuse` and `planned_future`
  - does not change the three-layer mapping architecture

- `mo_molden`
  - currently modeled as a likely analysis/workflow bundle rather than a standalone current task
  - final handling may converge toward the same pattern as `charges_cubes`

- `energy_force`
  - currently allowed as `compat_reuse` over existing periodic static concrete tasks because current static tasks already emit final force files
  - may later become its own first-class concrete task if force-specific monitoring / downstream logic becomes important enough

- a few `compat_reuse` labels on slab/interface static or MD lanes
  - these may later be tightened to `planned_future`
  - or promoted to `supported_now` if the concrete contracts are deliberately expanded

### What Is Already Stable

These parts should be treated as frozen enough for the next phase:

- `task_blueprint -> abstract_contract_family -> concrete_canonical_task_id`
- `recommended_periodicity = none|xy|xyz`
- `material_profile_compat` stays internal, not user-facing
- `charges_cubes` should not be treated as a standalone current task
- `cell_opt_slab` and `md_npt_f` are real future contract gaps, not parameter variants
- default policy of "do not auto-downgrade to the nearest concrete task"

### Practical Meaning

So "not fully frozen yet" does **not** mean:

- the current mapping layer is too unstable to use
- parameter-policy work must wait
- the runtime contract model is undecided

It **does** mean:

- some support labels on edge cells may still move
- a few future concrete task priorities may be reordered
- some bundle-vs-task decisions may still be refined

In other words:

> the foundation is fixed enough to keep building, but a few border tiles may still be re-aligned later.

## Parameter Policy Coverage Snapshot

This section tracks which parameter groups are already inside the policy/provenance/display loop, and which ones are still intentionally deferred.

### Already Inside Policy / Provenance / Dashboard Display

The following parameter groups are no longer considered deferred in v1:

- Core SCF / accuracy
  - `CUTOFF_RY`
  - `REL_CUTOFF_RY`
  - `EPS_DEFAULT`
  - `EPS_SCF`
  - `MAX_SCF`
  - `OUTER_EPS_SCF`
  - `OUTER_MAX_SCF`
  - `QS_EXTRAPOLATION`
  - `QS_EXTRAPOLATION_ORDER`
  - `SCF_GUESS`

- Sampling / kmesh
  - `KX`
  - `KY`
  - `KZ`
  - effective `KPOINT_SPACING_ANG_INV` as a derived diagnostic
  - hidden sampling state such as `SAMPLING_MODE` and `SAMPLING_SEED_CLASS`

- Empty-state / virtual-state controls
  - `ADDED_MOS`
  - `BAND_ADDED_MOS`
  - `ELEC_TEMP_K`

- MD controls
  - `MD_STEPS`
  - `TIMESTEP_FS`
  - `TEMPERATURE_K`
  - `THERMOSTAT_TYPE`
  - `THERMO_TIMECON_FS`
  - `PRESSURE_BAR`
  - `BARO_TIMECON_FS`
  - `NOSE_LENGTH`
  - `NOSE_MTS`
  - `NOSE_YOSHIDA`

- Geometry / cell controls
  - `MAX_GEO_ITER`
  - `MAX_CELL_ITER`
  - `MAX_FORCE`
  - `RMS_FORCE`
  - `MAX_DR`
  - `RMS_DR`
  - `EXTERNAL_PRESSURE_BAR`
  - `PRESSURE_TOLERANCE_BAR`
  - `KEEP_ANGLES`
  - `KEEP_SYMMETRY`
  - hidden alias `KEEP_SPACE_GROUP`
  - `OPTIMIZER`

- OT / mixing / smear / restart-facing controls
  - `OT_PRECONDITIONER`
  - `OT_MINIMIZER`
  - `OT_LINESEARCH`
  - `MIXING_METHOD`
  - `MIXING_ALPHA`
  - `MIXING_BETA`
  - `MIXING_NBROYDEN`
  - `SCF_SMEAR_METHOD`
  - `POISSON_SOLVER`
  - `WFN_RESTART_FILE_NAME`
  - `WFN_RESTART_LINE_OPTIONAL`

- Workflow / follow-on hidden flags
  - `FOLLOWON_FINAL_STATIC_REQUIRED`
  - `FOLLOWON_BRIDGE_STATIC_REQUIRED`
  - `FOLLOWON_ABSTRACT_FAMILY`
  - `FOLLOWON_BAND_ADDED_MOS`
  - `FOLLOWON_ENABLE_CHARGES_PATCH`
  - `FOLLOWON_ENABLE_CUBES`
  - `FOLLOWON_ENABLE_MO_MOLDEN`
  - `WFN_RESTART_RECOMMENDED`
  - `BAND_PATH_SPEC_SOURCE`

In other words, the high-frequency parameter path is already in a closed loop:

- policy evaluation
- provenance tracking
- preview summary
- dashboard grouped display
- parameter override syncing

### Still Intentionally Deferred

The following parameter areas are still deferred and should be treated as the remaining backlog, not as already-normalized policy:

- Deeper SCF algorithm details
  - `DIAGONALIZATION ALGORITHM`
  - additional `SMEAR` knobs beyond the current method/temperature baseline
  - richer `OUTER_SCF` heuristics by family / route / risk level

- Extended mixing families
  - alternative mixing methods and their family-specific parameter sets
  - non-Broyden mixing presets
  - route-dependent tuning beyond the current stable baseline

- k-point implementation details that are still template-level
  - `SYMMETRY OFF`
  - `WAVEFUNCTIONS REAL`
  - `FULL_GRID`
  - `PARALLEL_GROUP_SIZE`

- Restart/runtime artifact resolution details
  - exact restart file path selection policy
  - restart-history candidate ranking
  - attempt-aware artifact picking rules in the policy layer itself

- Output-format details
  - DOS / PDOS formatting controls such as `NDIGITS`, `COMPONENTS`
  - cube-output fine controls such as `NHOMO/NLUMO`
  - other print-format micro-settings

- Physics-specific advanced controls
  - DFT+U / +f knobs
  - spin-initialization and magnetic-state helper parameters
  - more detailed metal-specific smearing policy

### Practical Rule For Future Work

When deciding whether a parameter is still deferred, use this checklist:

1. Is it already represented in preview payloads and provenance?
2. Is it already surfaced in dashboard grouped summaries or parameter sources?
3. Does it already round-trip safely through render context and input preview?

If the answer is yes to those, it is no longer a true deferred item.

If not, it remains backlog and should be added deliberately rather than assumed to be "already covered".

## DerivedProfile Improvement Roadmap

This section documents the planned follow-up work for the structure-fact layer.

The motivation is straightforward:

- the builder/mapping layer now works end-to-end
- the parameter-policy layer now works end-to-end
- but the current `DerivedProfile` logic is still more heuristic than we want
- the most visible failure mode is over-aggressive interpretation such as
  "contains transition metal => metallic-risk too high"
  for systems like LLZTO and other ionic oxides

So the next cleanup target is:

> make `CIF -> DerivedProfile` more physical, more stable, and less coarse.

### Why This Needs A Dedicated Roadmap

At this point, the project no longer has a "parameter table problem".
It has a "structure interpretation quality" problem.

If `DerivedProfile` is too coarse:

- builder resolution becomes noisy
- motherboard conflicts become harder to interpret
- gamma-like vs explicit-k-like hints become less trustworthy
- parameter policy inherits bad assumptions

That is why the next structural work should be split into two phases instead of one large refactor.

### Phase 1

Intent:

- fix the highest-value misclassifications first
- improve physical realism without destabilizing the whole builder
- keep compatibility with the current mapping and parameter-policy architecture

Primary goals:

- stop classifying systems like LLZTO as strongly metallic just because d-elements are present
- stop classifying layered bulk / anisotropic bulk as slab just because one axis is longer
- clarify that `recommended_periodicity` is a builder recommendation for CP2K, not the raw CIF truth
- add confidence / reasons / warnings to key interpretation fields

Phase-1 work items:

- split `DerivedProfile` conceptually into:
  - `hard_structural_facts`
  - `heuristic_interpretation`
  - `compat_projection`
- rewrite the three most important decision axes:
  - `slab_like`
  - `large_cell`
  - `electronic_risk_profile.metallic_risk`
- add minimum uncertainty support for:
  - `recommended_periodicity`
  - `slab_like`
  - `vacuum_axis`
  - `large_cell`
  - `interface_like`
  - `metallic_risk`
- keep `system_profile` / `material_profile_compat` as compatibility outputs only
- add golden/regression examples for:
  - LLZTO-like ionic oxide
  - metal bulk
  - true slab with vacuum
  - layered bulk
  - buried interface
  - liquid/amorphous snapshot
  - boxed molecule in periodic cell

Expected result of phase 1:

- better physical interpretation where it matters most
- lower misclassification rate for metallic-risk and slab-like decisions
- more trustworthy builder decisions without a deep topology/chemistry overhaul

What phase 1 intentionally does not aim to finish:

- full interface stratification scoring
- full conservative/permissive topology graph framework
- full disorder / symmetry / oxidation-state machinery
- perfect long-term `DerivedProfile` architecture

In short:

> phase 1 fixes the mistakes that most directly hurt the current builder.

### Phase 2

Intent:

- turn `DerivedProfile` from a good builder heuristic into a more mature structure-interpretation layer
- make it stable enough to support future contracts, richer workflow planning, and more confident sampling hints

Primary goals:

- make topology/dimensionality classification more robust
- make vacuum/void analysis less shape-based and more structure-aware
- make `interface_like` an actual morphology signal instead of a thin motherboard echo
- improve chemistry-aware interpretation without pretending chemistry heuristics are hard facts

Phase-2 work items:

- add a more complete topology layer:
  - conservative connectivity
  - permissive connectivity
  - dual dimensionality interpretation
- add fuller void / vacuum metrics:
  - axis-wise empty-gap metrics
  - occupied-span fractions
  - stronger vacuum-axis confidence logic
- add richer interface heuristics:
  - composition stratification axis
  - composition stratification score
  - stronger buried-interface vs bulk separation
- add stronger order/disorder hints:
  - symmetry metadata
  - partial occupancy
  - disorder flags
  - order-hint classification
- add more systematic chemistry helpers:
  - common oxidation-state plausibility
  - stronger ionic-framework heuristics
  - more careful d/f open-shell risk interpretation
- refine compat projection only after the first two layers are stable

Expected result of phase 2:

- a more mature and explainable `DerivedProfile`
- cleaner support for future builder/runtime families
- more reliable basis for future routing and parameter-policy improvements

In short:

> phase 2 turns the structure-fact layer from "good enough" into "architecturally strong".

### Practical Guidance For New Threads

When opening a fresh implementation thread, use this framing:

- Phase 1:
  fix current high-cost misclassifications without destabilizing the builder
- Phase 2:
  deepen `DerivedProfile` into a more systematic structure-interpretation engine

That split is important because phase 1 is about immediate correctness,
while phase 2 is about long-term quality and extensibility.
