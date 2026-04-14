# P3 to P4 Handoff

## P3 已完成内容
- 已把数值精度与 SCF 相关主规则迁入 policy layer：
  - `NGRIDS`
  - `CUTOFF_RY`
  - `REL_CUTOFF_RY`
  - `EPS_DEFAULT`
  - `EPS_SCF`
  - `MAX_SCF`
  - `ADDED_MOS`
  - `BAND_ADDED_MOS`
  - `SCF_GUESS`
  - `QS_EXTRAPOLATION`
  - `QS_EXTRAPOLATION_ORDER`
- 已把 sampling 主规则迁入 policy layer：
  - `SAMPLING_MODE`
  - `SAMPLING_SEED_CLASS`
  - `KX/KY/KZ`
  - `KPOINT_SPACING_ANG_INV`
- 已把 output / properties 主规则迁入 policy layer 的 output bundle 表达：
  - `analysis_print_bundle` 现在带 `settings`、`reasons`、`requirements`、`apply_now`
  - band path 已变成 structured validation / requirement，不再只是字符串 warning
  - DOS / PDOS / band / charges / cubes / mo_molden 已有 bundle-level requirement 表达
- renderer 主路径已能把 bundle 翻译成当前任务的 CP2K print/properties block：
  - `band_structure_kpath`
  - `pdos_gamma_supercell`
- `preparation` 已改成先拿 policy 的 precision / sampling / output defaults，再走现有兼容流程。
- provenance 的 override 追加逻辑已补完：
  - patch / user override 不再覆盖前序推理链
  - 现在会保留类似 `motherboard_defaults -> derived_profile_modifiers -> patch` 的完整 history

## 变更过的文件列表

### Policy 层
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/__init__.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/models.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/registry.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/compat.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/engine.py`

### CP2K 核心接线
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/__init__.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/models.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/context.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/preparation.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/rendering.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/dashboard.py`

### 模板
- `/Users/chenn/Document2/autosimlab/autosimlab_cp2k_codex_pack/templates/aimd_npt_i_gamma.inp.j2`
- `/Users/chenn/Document2/autosimlab/autosimlab_cp2k_codex_pack/templates/aimd_nve_gamma.inp.j2`
- `/Users/chenn/Document2/autosimlab/autosimlab_cp2k_codex_pack/templates/aimd_nvt_gamma.inp.j2`
- `/Users/chenn/Document2/autosimlab/autosimlab_cp2k_codex_pack/templates/band_structure_kpath.inp.j2`
- `/Users/chenn/Document2/autosimlab/autosimlab_cp2k_codex_pack/templates/cell_opt_crystal_kpoints.inp.j2`
- `/Users/chenn/Document2/autosimlab/autosimlab_cp2k_codex_pack/templates/geo_opt_crystal_kpoints.inp.j2`
- `/Users/chenn/Document2/autosimlab/autosimlab_cp2k_codex_pack/templates/geo_opt_periodic_gamma_ot.inp.j2`
- `/Users/chenn/Document2/autosimlab/autosimlab_cp2k_codex_pack/templates/geo_opt_slab_xy.inp.j2`
- `/Users/chenn/Document2/autosimlab/autosimlab_cp2k_codex_pack/templates/pdos_gamma_supercell.inp.j2`
- `/Users/chenn/Document2/autosimlab/autosimlab_cp2k_codex_pack/templates/sp_periodic_kpoints_smearing.inp.j2`
- `/Users/chenn/Document2/autosimlab/autosimlab_cp2k_codex_pack/templates/vibrational_analysis_molecule.inp.j2`

### 测试与 fixtures
- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_policy.py`
- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_preparation.py`
- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_render.py`
- `/Users/chenn/Document2/autosimlab/tests/test_dashboard.py`
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/render_contexts/aimd_nve_gamma.yaml`
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/render_contexts/aimd_nvt_gamma.yaml`
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/render_contexts/band_structure_kpath.yaml`
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/render_contexts/geo_opt_periodic_gamma_ot.yaml`
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/render_contexts/pdos_gamma_supercell.yaml`
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/golden_render/pdos_gamma_supercell.inp`

## 当前分支 / 当前工作状态
- 当前分支：`ui-macos`
- 当前工作区是 dirty 的，包含本次 P3 相关改动。
- 工作区里还存在与本次任务无关的用户文件状态：
  - `AGENTS.md` 已修改
  - `AGENTS.override.md` 未跟踪
- 进入 P4 前不要清理或回滚这些用户侧文件。

## 已通过和未通过的验证

### 已通过
- `pytest -q tests/test_cp2k_policy.py tests/test_cp2k_render.py tests/test_cp2k_preparation.py`
  - 结果：`43 passed`
- `pytest -q tests/test_cp2k_launcher.py tests/test_cp2k_restart.py tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_from_cif tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_supports_builder_selection tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_returns_workflow_plan_metadata`
  - 结果：`12 passed`
- `python -m compileall src tests`
  - 结果：通过

### 未通过 / 未执行
- 没有发现仓库已配置的 lint 命令。
  - `pyproject.toml` 中未配置 `ruff` / `flake8` 等入口。
- 没有发现仓库已配置的 typecheck 命令。
  - `pyproject.toml` 中未配置 `mypy` / `pyright` 等入口。
- 没有跑全量 `pytest -q`。
  - 原因：当前 desktop sandbox 下，一批 `tests/test_dashboard.py` 的 HTTP endpoint 用例会因为本地端口绑定权限失败，和 P3/P4 代码正确性本身无关。

## 已知风险和遗留问题
- `renderer` 仍保留 legacy shim：
  - `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/rendering.py` 里的 `_legacy_analysis_bundle()`
  - 作用是兼容没有 `policy_output` 的 direct render_context 路径
  - 这意味着 renderer 主路径已经以 bundle 为主，但还不是完全无兼容代码
- output bundle 当前的“当前任务即时渲染”覆盖面只完整打通了：
  - `band_structure_kpath`
  - `pdos_gamma_supercell`
- `charges/cubes/mo_molden` 当前主要体现在：
  - structured bundle requirements
  - workflow/output metadata
  - 还没有对应 current-task template print block 的完整 current-task render 路径
- P4 迁移时要特别注意：
  - 不要让 output bundle 反向修改上游物理模型
  - 只允许它们申请前置条件、验证和 renderer-level print/property block 翻译

## P4 的明确范围：只做 MOTION 和 validations 迁移
- 只做 `MOTION` 相关参数、结构化 block 和对应 validations 的迁移。
- 不继续扩展 sampling / output / SCF 范围。
- 不重写 task mapping。
- 不改变 canonical `task_id` 语义。
- 不做新的 output bundle 扩展。
- 不做额外 UI 规范化。

### P4 应覆盖的方向
- `taskTopLevel` / `warningLines` 剩余与 `MOTION` 直接相关的部分
- `GEO / CELL / MD` 参数与结构化块的 policy ownership
- 结构化 validations 的进一步迁移
- renderer 对 `MOTION` block 的纯翻译化

## 对 P4 的实施建议：先改哪些文件，再改哪些文件

### 第一阶段：先改 policy 模型和 registry
优先改：
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/registry.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/engine.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/models.py`

目标：
- 把 `MOTION` 相关参数的 owner_class / merge_mode / render_slot 定下来
- 把 `MOTION` 相关 validations 做成 policy-native 结构化对象

### 第二阶段：再改 preparation 的兼容入口
然后改：
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/preparation.py`

目标：
- 让 `_recommended_parameters_for_task()` 继续瘦身
- 让 `MOTION` 相关默认值与前置条件由 policy 提供
- 只保留 preparation 里的 compatibility shim

### 第三阶段：最后改 renderer / context / templates
最后改：
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/rendering.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/context.py`
- 必要时改对应 template

目标：
- 让 renderer 只翻译 `MOTION` bundle / slot
- 尽量不在 renderer/context 内做任务判断或物理判断

### 第四阶段：测试顺序
建议按这个顺序补和跑：
1. `tests/test_cp2k_policy.py`
2. `tests/test_cp2k_preparation.py`
3. `tests/test_cp2k_render.py`
4. `tests/test_cp2k_launcher.py`
5. `tests/test_cp2k_restart.py`
6. dashboard preview 的非 HTTP 绑定测试

## Resume prompt for next thread
继续在 `/Users/chenn/Document2/autosimlab` 做 P4，但严格限制范围：只迁移 `MOTION` 和 `validations`，不要扩展 sampling / output / SCF / task mapping。当前分支是 `ui-macos`，工作区是 dirty 的，保留用户的 `AGENTS.md` 和未跟踪的 `AGENTS.override.md`。P3 已完成 precision/SCF、sampling、output bundle 迁移，相关验证已通过：`tests/test_cp2k_policy.py`、`tests/test_cp2k_render.py`、`tests/test_cp2k_preparation.py`、`tests/test_cp2k_launcher.py`、`tests/test_cp2k_restart.py` 和 dashboard preview 的非 HTTP 测试。请先从 `src/autosimlab/cp2k/policy/registry.py`、`src/autosimlab/cp2k/policy/engine.py`、`src/autosimlab/cp2k/policy/models.py` 开始，把 `MOTION` 参数和 structured validations 迁入 policy，再收缩 `src/autosimlab/cp2k/preparation.py`，最后才碰 `src/autosimlab/cp2k/rendering.py` / `src/autosimlab/cp2k/context.py` / template。不要开始 P5，不要顺手规范化 UI。
