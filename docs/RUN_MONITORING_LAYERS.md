# Run Monitoring Layers

这张图把当前 AutoSimLab runs 监控拆成 6 层：

1. 调度层：队列 / 运行 / 完成 / 丢失
2. 输入识别层：从输入判断任务族、run type、是否 AIMD
3. 任务判据层：按 task spec 评估 metric
4. 通用监控合同层：统一 progress / artifacts / key metrics / live signals
5. 自动化状态层：持续刷新 `live_monitor`
6. 展示层：dashboard / CLI 呈现

```mermaid
flowchart TD
    A["Remote Scheduler / Remote Files<br/>PBS or Slurm<br/>.out / .ener / .restart / artifacts"] --> B["Scheduler Layer<br/>automation.py<br/>poll_runs() / _fetch_job_status()"]
    A --> C["File Probe Layer<br/>automation.py<br/>monitor_live_runs() / remote_files"]

    D["Input / Task Detection Layer<br/>monitoring.py<br/>detect_cp2k_monitor_context()"] --> E["Monitor Kind<br/>cp2k_aimd / geometry_optimization / single_point / dos / band"]
    E --> F["Task-Spec Metric Layer<br/>cp2k/monitor.py<br/>evaluate()"]

    G["CP2K Task Spec<br/>task_specs/*.yaml<br/>metrics + continue_if / warn_if / stop_if"] --> F
    C --> F

    F --> H["Spec Result Layer<br/>status + metric_results + output_files"]
    D --> I["Generic Monitor Schema Layer<br/>monitoring.py<br/>monitor_schema()"]
    I --> J["Unified Monitor Contract<br/>progress_kind<br/>artifacts<br/>key_metrics<br/>task_signals"]
    H --> J
    B --> J

    J --> K["Automation State Layer<br/>automation.py<br/>_refresh_monitor_contract()<br/>live_monitor JSON"]
    K --> L["Dashboard UI Layer<br/>dashboard_ui.py<br/>Live Signals / Artifacts / Charts"]
    K --> M["CLI Layer<br/>hpcctl.py run show"]
```

## 层内职责

### 1. 调度层

- 文件：`src/autosimlab/automation.py`
- 作用：回答“作业在调度器里是什么状态”
- 典型字段：
  - `scheduler_state`
  - `status`
  - `running_started_at`

### 2. 输入识别层

- 文件：`src/autosimlab/monitoring.py`
- 入口：`detect_cp2k_monitor_context()`
- 作用：回答“这是什么任务”
- 典型输出：
  - `monitor_kind`
  - `task_family`
  - `run_type`
  - `ensemble`
  - `target_steps`

### 3. 任务判据层

- 文件：`src/autosimlab/cp2k/monitor.py`
- 数据源：`autosimlab_cp2k_codex_pack/task_specs/*.yaml`
- 作用：回答“这个任务是否健康、为什么”
- 典型机制：
  - 每个 metric 各自 parser
  - `continue_if`
  - `warn_if`
  - `stop_if`

### 4. 通用监控合同层

- 文件：`src/autosimlab/monitoring.py` + `src/autosimlab/automation.py`
- 作用：把不同任务投影到统一 UI 结构
- 四个核心块：
  - `progress`
  - `artifacts`
  - `key_metrics`
  - `task_signals`

### 5. 自动化状态层

- 文件：`src/autosimlab/automation.py`
- 关键函数：
  - `_initial_live_monitor()`
  - `_refresh_monitor_contract()`
  - `_update_spec_live_monitor_fields()`
  - `_update_spec_aimd_live_monitor()`
- 作用：把调度状态、任务判据、文件探测结果合成 `live_monitor`

### 6. 展示层

- 文件：
  - `src/autosimlab/dashboard_ui.py`
  - `src/autosimlab/hpcctl.py`
- 作用：把 `live_monitor` 变成用户可读的卡片与表格

## 三个共通抽象

这套设计里最适合作为跨任务共通骨架的，其实就是下面三层：

### Electronic Progress

- 适用于所有 DFT 类任务
- 关注：
  - `scf_iteration`
  - `scf_iteration_limit`
  - `last_scf_status`
  - `near_max_scf_ratio`
  - `energy_current_au`

### Ionic Progress

- 适用于 AIMD / GEO_OPT / CELL_OPT
- 关注：
  - `current_step`
  - `target_steps`
  - `last_step_duration_seconds`
  - `average_step_duration_seconds`
  - 温度 / 力 / 应力 / 体积

### Artifact Readiness

- 适用于 DOS / PDOS / BAND / 后处理任务
- 关注：
  - 关键产物是否出现
  - 产物是否可预览
  - 必需产物 ready 数量

## 现在这套的现实边界

- 对 CP2K：已经比较适合继续深挖
- 对 AIMD：目前最成熟
- 对“所有软件通用”：还没有完全抽象完

更稳的后续方向是把当前字段进一步收敛成统一接口：

```text
scheduler_state
electronic_progress
ionic_progress
artifact_readiness
health_decision
```

然后每个软件 / 任务族只负责把自己的输出映射进这 5 个接口，而不是直接面向页面拼字段。
