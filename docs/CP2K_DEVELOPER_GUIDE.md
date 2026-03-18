# CP2K Developer Guide

这份文档面向当前仓库的开发者，说明 AutoSimLab 里这套 spec-driven CP2K 流水线是怎么工作的，以及新增任务时应该改哪些地方。

当前实现的关键入口主要在：

- `src/autosimlab/cp2k/pack.py`
- `src/autosimlab/cp2k/repository.py`
- `src/autosimlab/cp2k/context.py`
- `src/autosimlab/cp2k/rendering.py`
- `src/autosimlab/cp2k/launcher.py`
- `src/autosimlab/cp2k/parsers.py`
- `src/autosimlab/cp2k/monitor.py`
- `src/autosimlab/cp2k/restart.py`
- `src/autosimlab/cp2k/analysis.py`
- `src/autosimlab/automation.py`
- `src/autosimlab/dashboard.py`
- `src/autosimlab/dashboard_ui.py`

任务契约来自外部 task pack：

- `../autosimlab_cp2k_codex_pack/catalog/task_catalog.yaml`
- `../autosimlab_cp2k_codex_pack/catalog/parser_catalog.yaml`
- `../autosimlab_cp2k_codex_pack/catalog/decision_rules.yaml`
- `../autosimlab_cp2k_codex_pack/schemas/task_spec.schema.json`
- `../autosimlab_cp2k_codex_pack/task_specs/*.yaml`
- `../autosimlab_cp2k_codex_pack/templates/*.inp.j2`

## 1. 任务加载与 Schema 校验

任务定义不是硬编码在 Python 里，而是先从 CP2K pack 读取。

核心对象：

- `Cp2kTaskRepository`
- `Cp2kPack`
- `TaskSpec`
- `TaskCatalogEntry`
- `ParserDefinition`
- `DecisionRules`

主要流程：

1. `discover_cp2k_pack_root()` 找到 pack 根目录。
2. `load_cp2k_pack()` 读取 catalog、task specs、parser catalog、decision rules、JSON Schema。
3. `validate_pack_payload()` 做一致性校验。

当前校验覆盖：

- `task_specs/*.yaml` 是否符合 `task_spec.schema.json`
- `task_id` 是否和文件名一致
- `task_catalog.yaml` 与 `task_specs/*.yaml` 是否一一对应
- `template` 路径是否存在
- `outputs.files[*].parser` 和 `monitoring.metrics[*].parser` 是否存在于 `parser_catalog.yaml`

相关测试：

- `tests/test_cp2k_pack.py`

如果 pack 校验失败，会抛：

- `Cp2kPackValidationError`

## 2. 模板渲染与参数校验

模板渲染入口：

- `build_render_context()`
- `Cp2kRenderService.build_context()`
- `Cp2kRenderService.validate_required_params()`
- `Cp2kRenderService.render()`

设计原则：

- 不发明 task rule
- 不静默补 `required_human_confirmation`
- restart 语义通过上下文显式控制，而不是模板里再判断业务逻辑

当前上下文来源分三层：

1. `PreparedStructure`
   提供 `CELL/COORD/KIND/BAND_PATH` 这类结构块。
2. `parameters`
   提供 task spec 要求的人确认参数。
3. `RestartRenderOptions`
   提供 `SCF_GUESS`、`EXT_RESTART_BLOCK_OPTIONAL`、`WFN_RESTART_LINE_OPTIONAL`。

当前有少量框架级默认值，但它们不是 `required_human_confirmation` 的静默代替：

- `PROJECT` 默认回退为 `task_id`
- `FLUSH_SHOULD_FLUSH` 默认 `T`
- `VDW_BLOCK_OPTIONAL` 默认空字符串
- `EPS_DEFAULT` 默认 `1.0E-10`
- 如果给了 `EPS_SCF` 但没给 `OUTER_EPS_SCF`，则复制 `EPS_SCF`
- `OUTER_MAX_SCF` 默认 `10`

注意：

- 上面这些默认值是模板/框架必需项，不替代 task spec 里列出的人工确认参数。
- `validate_required_params()` 会严格检查 `required_human_confirmation`。

相关测试：

- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_render.py`
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/render_contexts/`
- `/Users/chenn/Document2/autosimlab/tests/fixtures/cp2k/golden_render/`

## 3. 提交器与工作目录布局

提交准备入口：

- `Cp2kLaunchService.prepare_run_dir()`
- `CP2KWorkflowAdapter.render_submission_bundle()`

单个 run 的本地目录布局当前是：

```text
<run_dir>/
  inputs/
    input.inp
    context.json
    task_spec_snapshot.json
  submit/
    input.inp
    context.json
    task_spec_snapshot.json
    run.sh / job.pbs / job.slurm
  raw_results/
  parsed/
  figures/
  report/
```

关键约定：

- 提交输入文件统一叫 `input.inp`
- `context.json` 是 render context 的快照
- `task_spec_snapshot.json` 是当时 task spec 的可回放快照
- 主输出统一走 `-o $OUTPUT_FILE`
- `OUTPUT_FILE` 优先使用 `PROJECT.out`

也就是说，远端脚本现在遵守的是：

```bash
cp2k ... -i input.inp -o ${PROJECT}.out
```

而不是 shell 重定向。

这点非常重要，因为 monitor、restart、analysis 都依赖这个主输出入口稳定可预测。

Automation 层接法：

- `create_run()` / `import_run()` 会把 `task_id`、`context_file`、`task_spec_snapshot_file` 等元数据写到 `run.manifest["cp2k"]`
- `render_submission_bundle()` 会根据 `context.json` 回推出 `PROJECT.out`

## 4. 监控状态机

监控入口：

- `Cp2kMonitorService.evaluate()`
- `CP2KWorkflowAdapter.monitor_live_progress()`

当前 monitor 设计是：

1. 远端先探测文件列表和 mtime
2. 有变化时拉回本地 `raw_results/`
3. 用 `task_spec.monitoring.metrics` 驱动 parser
4. 用 spec-driven rule 聚合成任务状态
5. 回写 `live_monitor`

当前 spec-driven 状态枚举：

- `RUNNING_HEALTHY`
- `RUNNING_WARN`
- `STOP_RECOMMENDED`
- `STALLED_HARD`
- `FAILED`
- `FINISHED_OK`

映射到 `live_monitor` 后，当前 UI 主要消费：

- `health_state`
- `recommendation`
- `reasons`
- `progress_*`
- `artifacts`
- `key_metrics`
- `task_signals`
- `cp2k_monitor_status`

事件语义：

- `run.monitor_progress`
  有结构化进度推进时发
- `run.monitor_status`
  spec-driven monitor 状态变化时发
- `run.monitor_warning`
  进入 warning/stalled/failed/watch 时发

当前 parser 覆盖包括：

- `file_exists`
- `file_group_exists`
- `file_glob_exists`
- `file_freshness`
- `cp2k_main_out`
- `cp2k_main_out_status`
- `cp2k_ener_table`
- `extxyz_multiframe`
- `cp2k_xyz_forces`
- `cp2k_cell_table`
- `cp2k_stress_table`
- `cp2k_restart_text`
- `cp2k_bandstructure_text`
- `cp2k_dos_text`
- `cp2k_pdos_text`
- `cp2k_cartesian_eigs`

相关测试：

- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_monitor.py`
- `/Users/chenn/Document2/autosimlab/tests/test_automation.py`

## 5. 续跑机制

续跑入口：

- `Cp2kRestartService.plan_resume()`
- `Cp2kRestartService.build_resume_context()`
- `CP2KWorkflowAdapter.prepare_retry()`

三类 resume level：

1. `exact_resume`
2. `warm_restart_only`
3. `rerun_only`

实现原则：

- `exact_resume` 优先要求 `.restart`
- 如果 `exact_resume` 缺 `.restart` 但有 `.wfn`，当前会明确降级成 `warm_restart_fallback`
- `warm_restart_only` 只允许波函数暖启动
- `rerun_only` 不伪装成精确续跑

当前会写入 `run.manifest["cp2k"]` 的 restart 元数据包括：

- `resume_level`
- `resume_mode`
- `resume_files`
- `resume_notes`
- `restart_generation`

retry 流程：

1. run 进入 `awaiting_retry_approval`
2. 批准 `retry`
3. `prepare_retry()` 扫描 `raw_results/` 中的 restart/wfn/history
4. 重写 `inputs/context.json` 和 `input.inp`
5. 重新进入 submit 流

相关测试：

- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_restart.py`
- `/Users/chenn/Document2/autosimlab/tests/test_automation.py`

## 6. 后处理与图表产物

分析入口：

- `Cp2kAnalysisService.analyze()`
- `CP2KWorkflowAdapter.analyze_run()`
- `AutomationService.analyze_run()`

当前实现已经支持：

- `aimd_nvt_gamma`
- `aimd_npt_i_gamma`
- `geo_opt_periodic_gamma_ot`
- `geo_opt_crystal_kpoints`
- `geo_opt_slab_xy`
- `cell_opt_crystal_kpoints`
- `band_structure_kpath`
- `pdos_gamma_supercell`
- `vibrational_analysis_molecule`

产物布局：

- `parsed/`
  表格和中间 JSON
- `figures/`
  PNG 图
- `report/summary.json`

所有 PNG 文件名都严格来自 `task_spec.post_analysis.plots[*].output_png`。

当前 Automation run 上会记录：

- `analysis.summary_path`
- `analysis.table_paths`
- `analysis.plot_paths`
- `analysis.summary`

worker 也会对支持的已完成 CP2K run 做自动分析，前提是：

- `status == completed`
- 是 CP2K run
- `task_id` 在当前支持列表内
- 还没有现成的 `summary.json`

UI 当前已经能展示：

- summary metrics
- summary.json 链接
- 表格下载链接
- PNG 预览

相关测试：

- `/Users/chenn/Document2/autosimlab/tests/test_cp2k_analysis.py`
- `/Users/chenn/Document2/autosimlab/tests/test_automation.py`
- `/Users/chenn/Document2/autosimlab/tests/test_dashboard.py`

## 7. 如何新增一个任务模板

新增任务时，建议按下面顺序走。

### 第一步：扩 task pack

至少新增或更新：

- `catalog/task_catalog.yaml`
- `task_specs/<task_id>.yaml`
- `templates/<task_id>.inp.j2`

如果用了新 parser，还要更新：

- `catalog/parser_catalog.yaml`

如果用了新的状态聚合约定，再评估是否需要更新：

- `catalog/decision_rules.yaml`

### 第二步：确认渲染上下文

检查模板里的占位符是否都能从以下任一层提供：

- `PreparedStructure`
- `parameters`
- `RestartRenderOptions`

如果引入了新的结构块名，例如新的 `*_BLOCK` 字段，需要补：

- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/models.py`
- `/Users/chenn/Document2/autosimlab/src/autosimlab/cp2k/context.py`

### 第三步：确认 parser 与 monitor

检查 `task_spec.outputs.files[*].parser` 和 `monitoring.metrics[*].parser`：

- 若已存在，直接复用
- 若不存在，先在 `parsers.py` 补 parser

然后看 `Cp2kMonitorService._augment_values()` 是否需要补任务特有的二次指标，比如：

- `step_fraction`
- `rolling_rel_dev`
- `relative_improvement`
- `near_max_scf_ratio`

### 第四步：确认 analysis

如果新任务和已有任务同族，优先复用分析逻辑：

- geo opt 同族
- AIMD 同族
- band / pdos / vibration 各自一类

如果是新族：

1. 在 `analysis.py` 新增 `_analyze_<family>()`
2. 必要时在 `parsers.py` 补 parser
3. 保证 `summary.json`、CSV、PNG 文件名和 spec 一致

### 第五步：补测试

最低建议：

- pack/schema 测试
- render 测试
- monitor 测试
- restart 测试
- analysis 测试

当前测试文件入口：

- `tests/test_cp2k_pack.py`
- `tests/test_cp2k_render.py`
- `tests/test_cp2k_launcher.py`
- `tests/test_cp2k_monitor.py`
- `tests/test_cp2k_restart.py`
- `tests/test_cp2k_analysis.py`
- `tests/test_automation.py`
- `tests/test_dashboard.py`

### 第六步：确认 UI 是否需要暴露

如果新任务是要在 dashboard spec-submit 里直接选的：

- 不需要单独写死 task_id
- 只要 `target_payload` 里的 `cp2k_task_catalog` 能读取到，它就会自然出现在前端下拉框里

如果 UI 需要额外说明或更友好的表单，还可以继续增强：

- 目前 UI 还是以 `render_context` 文本框为主
- 未来可以按 `required_human_confirmation` 自动生成参数表单

## 当前开发建议

如果继续扩展这条线，优先级建议是：

1. 提升 parser 对真实 CP2K 输出版本差异的兼容性
2. 把 CP2K spec 提交从“文本 context”升级成“结构化表单”
3. 继续补剩余任务族的分析细节和可视化
4. 再考虑更深的自动路由和结构导入
