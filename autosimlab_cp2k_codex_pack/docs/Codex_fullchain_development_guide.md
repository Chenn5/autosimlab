# Codex 如何基于本包完成 AutoSimLab × CP2K 计算任务全链条开发

本文档面向 **Codex 开发者工作流**，目标不是解释 CP2K 物理本身，而是把这套模板包转成一套能真正上线的工程实现路径：

1. 接收用户上传的 `cif` 结构和任务请求
2. 自动判定应使用哪类 CP2K 任务模板
3. 渲染 `.inp`
4. 生成并提交作业脚本
5. 监控运行健康度与计算量
6. 在 walltime/失败后按任务规则续跑
7. 抓取输出、生成表格与图
8. 产出可给上层系统消费的结构化结果

---

## 1. Codex 在这个项目里的角色

这套包最适合让 Codex 扮演 **仓库内的端到端编码代理**：

- 读当前仓库
- 读取本包中的模板、YAML 规范和 schema
- 按阶段编写 Python/TypeScript/Go 等实现代码
- 运行单元测试、样例渲染、parser 回归测试
- 逐步把“模板包”落地成真正可运行的服务/CLI/worker

### 推荐工作方式

- 在 **仓库根目录** 启动 Codex，让它直接读取本包内容。
- 每个开发阶段单独给一个任务，不要一次性要求它写完整个平台。
- 先实现 **最窄可跑通链路**，再扩展到全部任务。
- 所有 parser、status rule 和 restart 逻辑都必须以本包中的机读文件为准，而不是让 Codex“凭感觉”改写物理逻辑。

---

## 2. 本包在全链条中的定位

本包不是应用本身，而是应用的 **约束层 + 领域配置层**。它已经定义了：

- 哪些 CP2K 任务被支持
- 每个任务要产出哪些文件
- 监控时读哪些文件、看哪些指标、何时预警/建议停止
- 续跑时依赖哪些文件、如何改写渲染上下文
- 任务结束后应该分析哪些文件、产出哪些图表

因此，Codex 要开发的真正代码应围绕这些目录展开：

- `templates/`：Jinja2 模板源
- `task_specs/`：任务规格主入口
- `catalog/task_catalog.yaml`：任务总表
- `catalog/parser_catalog.yaml`：parser 契约表
- `catalog/decision_rules.yaml`：状态聚合规则
- `catalog/restart_levels.yaml`：续跑级别定义
- `schemas/task_spec.schema.json`：task spec 结构校验

一句话概括：

> **Codex 不应重新定义任务规则，而应实现“读取规则并执行规则”的代码。**

---

## 3. 建议 Codex 搭建的仓库结构

推荐把本包合入主仓库后，按下面结构开发：

```text
repo/
  autosimlab_cp2k_codex_pack/
    ...本包原样放入...

  src/
    domain/
      task_types.py
      task_spec_models.py
      run_record_models.py
    structure/
      cif_loader.py
      structure_classifier.py
      kind_builder.py
      kpath_builder.py
      supercell_builder.py
    rendering/
      jinja_renderer.py
      context_builder.py
      validators.py
    launch/
      cp2k_launcher.py
      script_builder.py
      scheduler_adapters/
        slurm.py
        pbs.py
        local.py
    monitoring/
      poller.py
      metrics.py
      decision_engine.py
      freshness.py
    parsers/
      filesystem.py
      cp2k_main_out.py
      cp2k_ener.py
      cp2k_extxyz.py
      cp2k_forces.py
      cp2k_cell.py
      cp2k_stress.py
      cp2k_pdos.py
      cp2k_band.py
      cp2k_vib.py
    restart/
      restart_planner.py
      restart_context.py
    analysis/
      tables.py
      plotting.py
      exporters.py
    workflows/
      prepare_job.py
      submit_job.py
      monitor_job.py
      resume_job.py
      finalize_job.py
    api/
      models.py
      routes.py
    cli/
      main.py

  tests/
    fixtures/
    unit/
    integration/
    golden/
```

你也可以用别的语言，但模块职责最好保持一致。

---

## 4. Codex 应先实现哪些核心数据模型

建议先让 Codex 写清楚这 6 类模型。

### 4.1 `TaskCatalogEntry`
对应 `catalog/task_catalog.yaml` 的单个任务条目。

字段至少包含：
- `task_id`
- `display_name`
- `template`
- `summary`
- `applicability`

### 4.2 `TaskSpec`
对应 `task_specs/*.yaml`，是后续一切渲染、监控、续跑、分析的主数据对象。

至少应包括：
- `required_human_confirmation`
- `outputs`
- `monitoring`
- `restart`
- `post_analysis`
- `input_file_settings_that_enable_outputs`

### 4.3 `PreparedStructure`
由 CIF 或其他结构源转换而来，至少应包括：
- `cell_block`
- `coord_block`
- `kind_blocks`
- `periodicity`
- `is_slab`
- `needs_kpoints`
- `is_supercell`
- `band_path_block`（若适用）

### 4.4 `RenderContext`
是渲染模板的最终上下文，建议显式包含：
- 来自结构层的块
- 来自用户确认的关键物理参数
- 来自自动路由的任务类型
- 来自 restart 的续跑字段

### 4.5 `RunRecord`
建议把每个作业实例结构化保存成 JSON/DB 记录：
- `job_id`
- `project`
- `task_id`
- `input_path`
- `stdout_path`
- `working_dir`
- `scheduler_job_id`
- `status`
- `created_at`
- `submitted_at`
- `last_monitor_at`
- `restart_generation`
- `files_snapshot`
- `metrics_snapshot`
- `artifacts`

### 4.6 `AnalysisBundle`
任务完成后统一导出：
- 表格数据
- 图片路径
- 摘要指标
- 失败原因/告警摘要
- 是否可进入下一流程

---

## 5. Codex 应按什么顺序开发

不要直接让 Codex“一次性写完整平台”。建议分 9 个阶段。

### 阶段 A：读取并校验本包

目标：让仓库先能可靠读取 `task_catalog.yaml` 和全部 `task_specs/*.yaml`。

Codex 任务：
1. 编写 YAML 加载器
2. 用 `schemas/task_spec.schema.json` 校验每个 `task_spec`
3. 编写 `catalog` 与 `task_spec` 的 dataclass / pydantic model
4. 增加单元测试：所有内置 YAML 都能通过加载和 schema 校验

验收：
- `pytest` 通过
- 能列出全部 `task_id`
- 能读取任意任务的 `required_human_confirmation`

### 阶段 B：结构导入与任务路由

目标：从用户上传的 `cif` 和任务请求，得到一个确定的 `task_id` 和 `PreparedStructure`。

Codex 任务：
1. 实现 `cif_loader`
2. 判断是否 3D 周期、2D slab、非周期分子
3. 判断是否需要 k 点、是否建议 supercell、是否需要 band path
4. 根据用户请求（如 `aimd_nvt`、`band`、`geo_opt`）和结构属性，选定 `task_id`

建议的最小规则：
- `band` -> `band_structure_kpath`
- `pdos` 且要求 Γ 点超胞 -> `pdos_gamma_supercell`
- `aimd_nvt` -> `aimd_nvt_gamma`
- `aimd_npt` -> `aimd_npt_i_gamma`
- 周期 XY 或真空 slab -> `geo_opt_slab_xy`
- 小晶胞晶体 -> `geo_opt_crystal_kpoints`
- 大胞绝缘体 -> `geo_opt_periodic_gamma_ot`

验收：
- 给定一组 fixture 结构，可稳定路由到预期任务
- 边界条件（slab / band / pdos / molecule）有单测

### 阶段 C：模板渲染

目标：从 `task_spec + PreparedStructure + user parameters` 生成可提交 `.inp`。

Codex 任务：
1. 使用 Jinja2 渲染 `templates/*.inp.j2`
2. 实现缺失参数检查：若 `required_human_confirmation` 中缺字段，返回结构化错误
3. 对输出文件命名做统一展开：`{{PROJECT}}`
4. 对 restart 上下文做条件渲染

验收：
- 每个任务至少有一个最小 `render_context` fixture
- 渲染后 `.inp` 中包含必要输出块
- 不允许静默漏掉 `CHARGE / MULTIPLICITY / UKS / CUTOFF_RY ...`

### 阶段 D：提交器与脚本生成

目标：生成可提交的运行目录与脚本。

Codex 任务：
1. 生成工作目录
2. 落盘 `input.inp`、`run.sh`、`context.json`
3. 强制把主输出绑定到 `${PROJECT}.out`
4. 对接本地运行或调度器（先实现 local，再做 Slurm/PBS）

关键契约：
```bash
cp2k.popt -i input.inp -o ${PROJECT}.out
```

验收：
- `prepare_job` 会产出标准目录结构
- `submit_job` 返回结构化 `scheduler_job_id`
- 脚本中主输出命名固定且可预测

### 阶段 E：运行期监控

目标：按照 `task_specs/*` 中的 `monitoring` 规则轮询文件并做状态判定。

Codex 任务：
1. 实现 `file_exists / file_freshness / file_glob_exists`
2. 实现 `cp2k_main_out_status`
3. 实现 `cp2k_ener_table`
4. 实现 `extxyz_multiframe`
5. 实现 decision engine：把每个 metric 的 continue/warn/stop 判断聚合成最终状态

状态建议：
- `RUNNING_HEALTHY`
- `RUNNING_WARN`
- `STOP_RECOMMENDED`
- `STALLED_HARD`
- `FAILED`
- `FINISHED_OK`

验收：
- 对 `.ener` 与 `.out` 的 fixture 能输出结构化 metrics
- 能识别 success/fatal/stall
- monitor 结果可持久化到 `RunRecord`

### 阶段 F：续跑

目标：当作业因 walltime 中断或被建议终止后，可以自动生成续跑输入。

Codex 任务：
1. 读取 `task_spec.restart.resume_level`
2. 查找 `primary_files` 是否存在
3. 构造新的 `RenderContext`
4. 对 `exact_resume`：渲染顶层 `EXT_RESTART` + `WFN_RESTART_FILE_NAME` + `SCF_GUESS RESTART`
5. 对 `warm_restart_only`：仅恢复波函数暖启动
6. 对 `rerun_only`：不给“精确续跑”承诺，直接复制任务参数并重跑

验收：
- AIMD/几何优化可从 `.restart` 生成新输入
- 单点/BAND/PDOS 至少能用 `.wfn` 暖启动
- 续跑上下文变更有单元测试

### 阶段 G：后处理与图表

目标：作业结束后按 `post_analysis` 生成统一分析产物。

Codex 任务：
1. 按 parser 读取对应输出文件
2. 生成 `derived_tables`
3. 生成 `plots`
4. 导出 `summary.json`

典型产物：
- AIMD：温度-时间、能量-时间、cpu_time_per_step 曲线
- 几何优化：能量/最大力 vs step、最终结构
- cell_opt：体积/晶格常数 vs step
- PDOS：total DOS/PDOS 曲线
- BAND：带结构图
- 振动分析：频率列表、虚频检查、模式文件路径

验收：
- 每个任务至少能生成一个 `summary.json`
- 图片路径和表格路径固定、可被上层系统引用

### 阶段 H：上层接口

目标：让外部系统能通过 API 或 CLI 调用。

建议最小接口：
- `prepare_task(request)`
- `submit_task(run_id)`
- `monitor_task(run_id)`
- `resume_task(run_id)`
- `finalize_task(run_id)`
- `get_task_report(run_id)`

### 阶段 I：回归测试

目标：确保 Codex 后续继续迭代时不会把规则改坏。

至少准备这三类测试：
1. **golden render**：固定上下文 -> 固定 `.inp`
2. **golden parse**：固定输出文件 -> 固定 metrics / tables
3. **golden decision**：固定 metrics -> 固定状态

---

## 6. Codex 开发时必须遵守的硬约束

### 6.1 不要发明新任务名
任务必须来自 `catalog/task_catalog.yaml`。

### 6.2 不要静默补物理参数
`required_human_confirmation` 列出的参数，只能：
- 来自用户明确确认
- 来自系统默认策略且被标记为“待确认”

不能让 Codex 悄悄写死到代码里并伪装成“通用真值”。

### 6.3 所有监控逻辑都应来自 `task_spec`
监控不是硬编码在 Python 里，而应基于：
- `outputs.files`
- `monitoring.metrics`
- `decision_rules.yaml`

### 6.4 续跑级别不能混用
- `exact_resume`：必须要求 `.restart`
- `warm_restart_only`：不能声称恢复了完整动力学状态
- `rerun_only`：不能伪装成“真正续跑”

### 6.5 图表命名要稳定
因为上层系统会抓取路径，所以图片命名要严格按 `post_analysis.plots[*].output_png`。

---

## 7. Codex 最好先做的“最小闭环”

建议第一个可运行闭环只做这 3 个任务：

1. `geo_opt_periodic_gamma_ot`
2. `aimd_nvt_gamma`
3. `band_structure_kpath`

原因：
- 分别覆盖“静态优化 / 长时间动力学 / 电子性质作图”三种最典型工作流
- 可以同时验证 `.out`、`.ener`、`extxyz`、`.bs` 四类关键解析器
- 能把重启、监控、后处理全部串起来

最小闭环完成后，再扩展到其余 8 个任务。

---

## 8. 推荐 Codex 输出的工程产物

要求 Codex 最终不是只交代码，而应交下面这些可验收产物：

### 8.1 代码模块
- 模板渲染器
- 任务路由器
- parser 实现
- monitor 决策器
- restart planner
- post-analysis 导出器

### 8.2 示例与 fixture
- 示例 CIF
- 示例 `render_context`
- 示例运行目录
- 示例解析输出

### 8.3 测试
- 单元测试
- integration test
- golden test

### 8.4 文档
- API/CLI 使用文档
- 新增任务如何接入的开发文档
- parser 兼容性说明
- 调度器适配说明

---

## 9. 给 Codex 的推荐任务拆分方式

不要给 Codex 一个大而泛的命令，例如：

> “把整个 AutoSimLab 的 CP2K 平台全部实现。”

更好的做法是分阶段下任务。

### 任务 1：建模与加载
> 读取 `autosimlab_cp2k_codex_pack/catalog/task_catalog.yaml`、全部 `task_specs/*.yaml` 和 `schemas/task_spec.schema.json`，实现 Python 数据模型、加载器和 schema 校验，并为所有内置 task spec 写通过测试。

### 任务 2：模板渲染
> 基于 `templates/*.inp.j2` 和 `examples/*.yaml`，实现 Jinja2 渲染器、参数缺失检查和渲染测试。保证 `.inp` 中包含任务要求的关键输出块。

### 任务 3：监控最小链路
> 实现 `file_exists`、`file_freshness`、`cp2k_main_out_status`、`cp2k_ener_table` 和 decision engine；以 `aimd_nvt_gamma` 为例实现 monitor，并产出结构化状态 JSON。

### 任务 4：续跑
> 读取 `restart.resume_level` 与 `restart.how_to_render`，实现 `exact_resume / warm_restart_only / rerun_only` 三类续跑上下文生成器，并为 AIMD 与 GEO_OPT 各写一个测试。

### 任务 5：后处理
> 实现 `.ener`、`extxyz`、`.bs`、`.pdos` 的 parser 与 plotting，按 task spec 生成 `summary.json`、表格和 PNG。

---

## 10. Codex 生成代码时的验收口径

建议把下面这些 Done Criteria 直接给 Codex：

### A. 渲染正确
- 所有模板能被成功渲染
- 缺失关键参数时返回结构化错误
- 输出文件路径与 task spec 一致

### B. 提交正确
- 工作目录结构固定
- 主输出始终是 `{PROJECT}.out`
- 调度器适配层返回结构化 job id

### C. 监控正确
- 能识别 success/fatal/stall
- 能生成 `RUNNING_HEALTHY / WARN / STOP_RECOMMENDED / FAILED / FINISHED_OK`
- 状态判定可回放、可测试

### D. 续跑正确
- 能从已有工作目录生成续跑输入
- 不误把暖启动说成精确续跑

### E. 分析正确
- 每个任务都有可抓取的 `summary.json`
- 每个 plot 都有固定输出路径

### F. 测试正确
- 新增任务或 parser 时必须补测试
- golden render 与 golden parse 不可回归

---

## 11. 推荐 Codex 先实现的内部接口

下面这组接口足够把全链条串起来：

```python
class TaskRepository:
    def list_tasks(self) -> list[str]: ...
    def get_task_spec(self, task_id: str) -> TaskSpec: ...

class StructurePreparer:
    def prepare_from_cif(self, cif_path: str, request: dict) -> PreparedStructure: ...

class TaskRouter:
    def select_task(self, request: dict, structure: PreparedStructure) -> str: ...

class RenderService:
    def build_context(self, task_id: str, structure: PreparedStructure, params: dict) -> dict: ...
    def render(self, task_id: str, context: dict) -> str: ...

class LaunchService:
    def prepare_run_dir(self, task_id: str, rendered_input: str, context: dict) -> RunRecord: ...
    def submit(self, run: RunRecord) -> RunRecord: ...

class MonitorService:
    def collect_metrics(self, run: RunRecord) -> dict: ...
    def decide_status(self, task_id: str, metrics: dict) -> str: ...

class RestartService:
    def can_resume(self, run: RunRecord) -> bool: ...
    def build_resume_context(self, run: RunRecord) -> dict: ...

class AnalysisService:
    def analyze(self, run: RunRecord) -> AnalysisBundle: ...
```

Codex 不一定要照这个命名，但建议接口层次清晰、可测试。

---

## 12. 如何把这套包封装成 Codex 可重复使用的“技能”

为了让 Codex 在不同仓库里都能按同样方式工作，建议把本包中的关键说明整理成一个 skill 目录，例如：

```text
skills/
  autosimlab-cp2k/
    SKILL.md
```

`SKILL.md` 应告诉 Codex：
- 先读哪些文件
- 任务规则以哪些 YAML 为准
- 新功能必须补哪些测试
- 哪些物理参数不能擅自默认
- 续跑和监控应如何实现

本包已附带一个可直接使用的 skill 示例。

---

## 13. 最后建议：让 Codex 以“阶段提交”而不是“一次性大改”工作

最稳妥的实操节奏：

1. 建立 git checkpoint
2. 让 Codex 只做一个阶段
3. 运行测试
4. 人工检查关键 diff
5. 合并
6. 再进入下一个阶段

这样做的好处是：
- 物理/监控/续跑约束不会在一次大改中被破坏
- 更容易定位 parser 与任务规则的回归
- 更适合把 Codex 真正接进生产开发流程

---

## 14. 一条最实用的总指令

如果你要把这套包直接交给 Codex，最实用的一条总指令可以是：

> 读取 `autosimlab_cp2k_codex_pack/` 中的模板、task specs、catalog 和 schema，把它们实现成一个可测试的 CP2K 作业流水线：包含结构导入、任务路由、模板渲染、脚本生成、作业提交、运行监控、续跑、输出解析、图表产出和结果导出。不要发明新的任务规则，所有任务边界、输出文件、监控指标、续跑等级和后处理要求都以包内 YAML/JSON 为准；先实现最小闭环（`geo_opt_periodic_gamma_ot`、`aimd_nvt_gamma`、`band_structure_kpath`），并补齐测试。

