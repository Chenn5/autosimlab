# 给 Codex 的提示词与执行剧本

这份文件不是产品文档，而是给实际使用 Codex 的人一套可复制的提示词模板。

---

## 1. 首次进入仓库时的提示词

```text
先阅读 autosimlab_cp2k_codex_pack/README.md、catalog/task_catalog.yaml、catalog/parser_catalog.yaml、catalog/decision_rules.yaml、schemas/task_spec.schema.json，以及 docs/ 下的说明。然后给我一个分阶段开发计划：先做数据模型和加载器，再做模板渲染，再做提交器和监控，再做续跑和后处理。不要直接开始大规模改动，先列出你将新增的模块、测试和接口。
```

---

## 2. 实现任务加载器

```text
基于 autosimlab_cp2k_codex_pack/catalog/task_catalog.yaml、task_specs/*.yaml 和 schemas/task_spec.schema.json，实现 Python 数据模型、YAML 加载器和 schema 校验。要求：
1. 所有内置 task spec 均可通过加载和校验；
2. 对缺失字段或非法 parser 名给出结构化错误；
3. 补充单元测试。
```

---

## 3. 实现模板渲染器

```text
基于 autosimlab_cp2k_codex_pack/templates/*.inp.j2 和 examples/*.yaml，实现 Jinja2 渲染器。要求：
1. 输入为 task_id + render_context；
2. 渲染前检查 required_human_confirmation 是否缺失；
3. 输出为可提交的 CP2K 输入文件文本；
4. 为至少 3 个任务写 golden render tests。
```

---

## 4. 实现运行目录和启动器

```text
实现一个 prepare_run_dir + submit 的最小工作流。要求：
1. 工作目录中保存 input.inp、context.json、run.sh；
2. cp2k 主输出固定为 {PROJECT}.out；
3. 先支持 local backend，再为 Slurm 预留接口；
4. 补充测试，验证 run.sh 中包含正确输出重定向。
```

---

## 5. 实现监控器

```text
先实现以下 parser：file_exists、file_freshness、cp2k_main_out_status、cp2k_ener_table、extxyz_multiframe。然后实现 monitor engine：读取 task spec 中 monitoring.metrics，计算 continue/warn/stop，按 decision_rules.yaml 聚合成状态。先以 aimd_nvt_gamma 为目标完成端到端测试。
```

---

## 6. 实现续跑

```text
实现 restart planner。它必须读取 task spec 的 restart.resume_level、primary_files、fallback_files 和 how_to_render，并按 exact_resume / warm_restart_only / rerun_only 三类输出新的 render_context。不要把 warm restart 说成 exact resume。请补测试。
```

---

## 7. 实现后处理与图表

```text
实现 analysis pipeline。读取 task spec.post_analysis 中的 files_used、derived_tables 和 plots，生成 summary.json、表格文件和 PNG。优先支持 aimd_nvt_gamma、geo_opt_periodic_gamma_ot、band_structure_kpath。请为图表命名使用 task spec 指定的 output_png。
```

---

## 8. 让 Codex 自检的提示词

```text
请检查你刚才的实现是否违反了 autosimlab_cp2k_codex_pack 的契约：
1. 是否发明了不存在的 task_id；
2. 是否把 required_human_confirmation 参数静默写死；
3. 是否未按 task spec 输出要求生成文件；
4. 是否把 warm restart 误判为 exact resume；
5. 是否漏写测试。
如有问题，请修正并解释修改理由。
```

---

## 9. 让 Codex 收尾的提示词

```text
请为当前实现补齐开发者文档：
1. 任务加载与 schema 校验；
2. 模板渲染和参数校验；
3. 提交器与工作目录布局；
4. 监控状态机；
5. 续跑机制；
6. 后处理和图表产物；
7. 如何新增一个任务模板。
同时更新 README。
```

