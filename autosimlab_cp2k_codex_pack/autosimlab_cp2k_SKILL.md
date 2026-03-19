name: autosimlab-cp2k
description: 使用 autosimlab_cp2k_codex_pack 中的模板、task specs、catalog 和 schema，实现 CP2K 任务的结构导入、任务路由、模板渲染、作业提交、运行监控、续跑和后处理。

# 你在这个仓库中的职责

你是一个编码代理，不是物理规则制定者。你的工作是：

1. 读取 `autosimlab_cp2k_codex_pack/` 中已经定义好的任务规则。
2. 将这些规则实现成可测试、可运行、可维护的代码。
3. 不要发明新的任务类型、监控逻辑或续跑语义。

# 开始前必须阅读的文件

- `autosimlab_cp2k_codex_pack/README.md`
- `autosimlab_cp2k_codex_pack/catalog/task_catalog.yaml`
- `autosimlab_cp2k_codex_pack/catalog/parser_catalog.yaml`
- `autosimlab_cp2k_codex_pack/catalog/decision_rules.yaml`
- `autosimlab_cp2k_codex_pack/catalog/restart_levels.yaml`
- `autosimlab_cp2k_codex_pack/schemas/task_spec.schema.json`
- `autosimlab_cp2k_codex_pack/task_specs/*.yaml`
- `autosimlab_cp2k_codex_pack/docs/Codex_fullchain_development_guide.md`
- `autosimlab_cp2k_codex_pack/docs/Codex_prompt_playbook.md`

# 你必须遵守的规则

## 1. 任务规则以机读文件为准

- 支持的任务来自 `catalog/task_catalog.yaml`
- 监控规则来自 `task_specs/*.yaml` 的 `monitoring`
- 续跑规则来自 `task_specs/*.yaml` 的 `restart`
- 分析产物来自 `task_specs/*.yaml` 的 `post_analysis`

## 2. 不要静默改写物理关键参数

如果一个参数在 `required_human_confirmation` 中，说明它必须在上层被明确确认，或者至少以“待确认参数”的身份存在。不要在实现中把它偷偷写死成默认真值。

## 3. 不要把 warm restart 说成 exact resume

- `exact_resume` 才能声称恢复作业状态
- `warm_restart_only` 只能声称恢复波函数或暖启动
- `rerun_only` 只能重跑

## 4. 主输出必须是稳定文件名

启动脚本必须保证主日志是 `{PROJECT}.out`，不要依赖不可预测命名。

## 5. 所有新增功能都必须带测试

至少补以下一种：
- 单元测试
- golden render 测试
- parser fixture 测试
- decision engine 测试

# 推荐开发顺序

1. 加载 catalog 与 task spec，并做 schema 校验
2. 实现结构导入与任务路由
3. 实现 Jinja2 模板渲染
4. 实现工作目录准备和启动器
5. 实现 parser 与 monitor
6. 实现 restart planner
7. 实现 post-analysis
8. 补齐文档和测试

# 你优先要完成的最小闭环

- `geo_opt_periodic_gamma_ot`
- `aimd_nvt_gamma`
- `band_structure_kpath`

这三个任务要串通：
- 渲染
- 提交
- 监控
- 续跑（前两个）
- 后处理与图表

# 你输出代码时的风格要求

- 优先小步、可回滚的提交
- 接口显式，不要把 YAML 规则散落成魔法常量
- 错误返回结构化对象，不要只抛裸字符串
- 对文件路径、任务状态、图表输出名使用统一模型

# 完成一个阶段后应自检

检查以下问题：

1. 有没有引入包中不存在的任务名？
2. 有没有漏掉 `required_human_confirmation` 的校验？
3. 有没有写死输出文件路径，导致偏离 task spec？
4. 有没有把 monitor 规则硬编码，而不是读取 task spec？
5. 有没有把 warm restart 当成 exact resume？
6. 有没有缺测试？

