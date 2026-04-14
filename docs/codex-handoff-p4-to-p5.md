# P4 to P5 Handoff

## P4 本轮完成内容
- 已把以下 `MOTION` 参数的默认值 / provenance / policy ownership 迁入 policy layer：
  - `TIMESTEP_FS`
  - `THERMO_TIMECON_FS`
  - `BARO_TIMECON_FS`
  - `PRESSURE_BAR`
  - `MAX_GEO_ITER`
  - `MAX_CELL_ITER`
  - `KEEP_SPACE_GROUP`
- `Validation` 模型现在带结构化字段：
  - `kind`
  - `condition`
  - `scenarios`
- policy output 现在会显式产出 `warn / require / forbid` 三类 validation。
- `preparation` 现在会先拿 policy 的 motion defaults，再进入现有兼容流程。
- `recommended_params_summary` 现在会带 `validations`，同时保留旧的 `policy_warnings / blocked_requirements` 兼容字段。
- renderer 已有回归测试保证：当调用方不给 motion 参数时，可以优先消费 `policy_output.render_payload` 的 motion 值。
- P4b 已完成：
  - 已移除 `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/context.py` 中与 `MOTION` 直接相关的 task-based fallback
  - 不再在 `build_render_context()` 里静默补 `OPTIMIZER`
  - 不再在 `build_render_context()` 里静默补 `THERMOSTAT_TYPE / NOSE_*`
  - direct render 路径改为要求这些值显式来自 policy output 或显式 params

## 本轮新增的 motion validation codes
- `motion.md.timestep.required`
- `motion.md.thermo_timecon.required`
- `motion.md.pressure.required`
- `motion.md.baro_timecon.required`
- `motion.geo.max_iter.required`
- `motion.cell.max_iter.required`
- `motion.cell.keep_space_group.alias`
- `motion.md.timestep.forbid_non_md`
- `motion.md.thermo_timecon.forbid_non_thermostatted_md`
- `motion.md.pressure.forbid_non_npt`
- `motion.md.baro_timecon.forbid_non_npt`
- `motion.geo.max_iter.forbid_non_geo_opt`
- `motion.cell.max_iter.forbid_non_cell_opt`
- `motion.cell.keep_space_group.forbid_non_cell_opt`

## 本轮变更文件

### Policy 层
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/models.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/registry.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/engine.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/policy/compat.py`

### Preparation / render 接线
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/context.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/preparation.py`

### 测试
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/render_contexts/aimd_nvt_gamma.yaml`
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/render_contexts/geo_opt_periodic_gamma_ot.yaml`
- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_policy.py`
- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_preparation.py`
- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_render.py`
- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_launcher.py`

### 文档
- `/Users/chenn/Document2/autosimlab/docs/codex-handoff-p4-to-p5.md`

## 验证

### 已通过
- `python3 -m pytest -q tests/test_cp2k_policy.py tests/test_cp2k_preparation.py tests/test_cp2k_render.py`
  - 结果：`46 passed`
- `python3 -m pytest -q tests/test_cp2k_policy.py tests/test_cp2k_preparation.py tests/test_cp2k_render.py tests/test_cp2k_launcher.py tests/test_cp2k_restart.py`
  - 结果：`58 passed`
- `python3 -m pytest -q tests/test_cp2k_launcher.py tests/test_cp2k_restart.py tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_from_cif tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_supports_builder_selection tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_returns_workflow_plan_metadata tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_supports_nose_thermostat tests/test_dashboard.py::test_dashboard_service_preview_cp2k_spec_task_supports_nve_task`
  - 结果：`19 passed`
- `python3 -m compileall src tests`
  - 结果：通过

### lint / typecheck
- 当前仓库没有发现已配置的 lint 命令。
  - `pyproject.toml` 只有 `[tool.pytest.ini_options]`
  - 未配置 `ruff` / `flake8`
- 当前仓库没有发现已配置的 typecheck 命令。
  - 未配置 `mypy` / `pyright`

### 全量 pytest
- `python3 -m pytest -q`
  - 结果：`21 failed, 311 passed`
  - 主要失败原因仍是 desktop sandbox 下本地 socket / HTTP 绑定权限限制：
    - `tests/test_dashboard.py` 一批 `ThreadingHTTPServer(("127.0.0.1", 0), ...)`
    - `tests/test_vpn.py` 的本地 SOCKS5 probe server
  - 另有两个非 P4 本次变更文件上的现存失败：
    - `tests/test_automation.py::test_cp2k_live_monitor_prefers_spec_monitor_when_task_metadata_is_present`
    - `tests/test_automation.py::test_cp2k_live_monitor_populates_vibrational_diagnostics`

## Renderer / context 检查结论

### 已经没有明显残留的部分
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/rendering.py`
  - `Cp2kRenderService.build_context()` 已优先吃 `policy_output.render_payload`
  - 当前没有直接对 `TIMESTEP_FS / PRESSURE_BAR / MAX_*_ITER` 做新的任务分支判断
  - structured validations 也没有在这里重新生成

### 仍然残留的业务决策
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/context.py`
  - 已移除 `OPTIMIZER` 与 `THERMOSTAT_TYPE / NOSE_*` 的 motion fallback
  - 仍保留 `SCF_SMEAR_METHOD / MIXING_*` 这类非 motion task-based fallback
- 这意味着：
  - 就 `MOTION` 而言，renderer 依赖的 `context.py` 已不再持有直接兜底决策
  - 但从更宽的 P5 视角看，`context.py` 仍不是完全“无业务决策”的纯 translation helper

## 风险点
- direct render 路径现在会更严格：
  - 如果调用方绕过 preparation / policy，又没有显式传 `OPTIMIZER` 或 `THERMOSTAT_TYPE / NOSE_*`，render 会报缺参，而不再静默补默认
  - 这符合当前 P4b 目标，但意味着旧的“裸 build_render_context 也能自动补 motion 默认”假设已经被显式打破
- `recommended_params_summary` 目前是“双轨制”：
  - 新的 `validations`
  - 旧的 `policy_warnings / blocked_requirements`
  - UI 若继续读旧字段，P5 前需要明确切换计划。
- `MOTION` 还有一部分参数未一起收口：
  - `THERMOSTAT_TYPE`
  - `MD_STEPS`
  - `TEMPERATURE_K`
  - `MAX_FORCE`
  - `PRESSURE_TOLERANCE_BAR`
  - `KEEP_ANGLES`
- `rendering.py` 仍保留 `_legacy_analysis_bundle()`，虽然它不属于本轮 motion 范围，但说明 renderer 还带 compatibility shim。

## 建议 reviewer 重点看
- `policy/engine.py`
  - `_resolve_motion_scope()` 的默认值、override 追加、以及 `warn / require / forbid` 分类是否符合当前行为
- `preparation.py`
  - `_recommended_parameters_for_task()` 是否真的改成“消费 policy motion defaults”，而不是继续在本地重算
  - `_evaluate_minimum_parameter_policy()` 是否只保留兼容记录，而不是继续主导 motion 决策
- `context.py`
  - motion fallback 的移除是否只影响 direct render 的缺参行为，而没有回归 preview / launcher / restart 主链路
- 测试
  - `tests/test_cp2k_policy.py`
  - `tests/test_cp2k_preparation.py`
  - `tests/test_cp2k_render.py`
  - `tests/test_cp2k_launcher.py`
  - 特别看 forbid 类 validation 是否只是“结构化表达当前不合法场景”，没有偷偷改动旧行为

## 是否可以开始 P5
- 结论：`就 P4 范围而言，现在可以开始 P5。`
- 原因：
  - 目标 motion 参数已迁入 policy
  - structured validations 已落地
  - `context.py` 里的 motion fallback 已清掉
- 仍需带着进入 P5 的已知兼容债务：
  - `context.py` 里还保留非 motion 的 `SCF_SMEAR_METHOD / MIXING_*` task-based fallback
  - UI 还未完全切到只读新的 `validations`

## Resume prompt for next thread
P4 已基本收口完成。下一线程如果开始 P5，请以 `/Users/chenn/Document2/autosimlab/docs/codex-handoff-p4-to-p5.md` 为准，不要回头重做 P4。本轮已经移除了 `src/autosimlab/cp2k/context.py` 中与 `MOTION` 直接相关的 fallback，P5 应重点处理 renderer/context 剩余的非 motion task fallback、UI 对 structured validations/provenance 的消费切换，以及 render_slot 进一步纯化。
