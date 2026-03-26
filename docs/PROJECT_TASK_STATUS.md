# AutoSimLab Project Task Status

这份状态表只记录 2026-03-26 重排之后这条主线的推进状态，不改固定框架。

说明：

- 这里的状态表示“本轮人工校对 / 质量闭环”的完成度，不等于“代码里是否已经接过某个功能”
- 每次完成一项明确工作后，更新对应状态、日期和备注
- 允许的状态值：`todo` / `doing` / `blocked` / `done` / `skip`

## 项目级状态

| item_id | 项目项 | 状态 | 最后更新 | 备注 |
| --- | --- | --- | --- | --- |
| P0 | 开发主线与 daily_todos 重排 | done | 2026-03-26 | 已按新顺序固定为：`geo` 三任务 -> `cell_opt` -> `aimd_npt_i_gamma` -> 其他静态 / 后处理 -> ML-MD -> 完整 analysis |
| P1 | `aimd_nvt_gamma` baseline 到监控运行 | done | 2026-03-26 | 作为当前最稳的 live-monitor baseline；后续只做回归守护，不再作为今天的主线 |
| P2 | `geo_opt_periodic_gamma_ot` 输入科学性复核 | doing | 2026-03-26 | 工程面到监控运行基本已通，当前只剩 `inp` 科学性与人工确认边界需要收口 |
| P3 | `geo_opt_crystal_kpoints` 输入科学性复核 | todo | 2026-03-26 | 计划在当前 `geo` 收口阶段一起完成 |
| P4 | `geo_opt_slab_xy` 输入科学性复核 | todo | 2026-03-26 | 计划在当前 `geo` 收口阶段一起完成 |
| P5 | GEO 三任务稳定出数据闭环 | doing | 2026-03-26 | 三个任务的工程链路基本具备，等输入科学性逐个核清后再正式收口 |
| P6 | `cell_opt_crystal_kpoints` 全链条到 monitor / retry | todo | 2026-03-26 | 下一阶段主任务；要在 `geo` 基础上把 monitor、retry / restart 都补齐并检查一遍 |
| P7 | `aimd_npt_i_gamma` 全链条到 monitor / retry | todo | 2026-03-26 | 排在 `cell_opt` 之后；重点复用晶胞变化相关证据链 |
| P8 | 其他静态与后处理任务族收口 | todo | 2026-03-26 | `sp` / `pdos` / `band` / `vibrational` 等后置到主线数据源稳定之后 |
| P9 | ML 辅助 MD downstream chain | todo | 2026-03-26 | `deepmd`、`gpumd` 等相关后续链路后置 |
| P10 | analysis / postprocessing 完整化 | todo | 2026-03-26 | 等真实数据积累后再系统补完整，不提前做空壳 |
| P11 | 基于监控数据的自动诊断与推荐修改 | todo | 2026-03-26 | 放在 analysis 之后推进；目标是让诊断结论、证据来源和推荐修改建立在真实 monitor 数据上，而不是泛泛建议 |

## 任务推进状态

说明：

- 四列分别表示：`输入科学性` / `到监控运行` / `retry/restart` / `analysis/后处理`
- 当前表述遵循“本轮要不要继续投入”的口径，而不是简单表示仓库里有没有模板或 parser

| task_id | 输入科学性 | 到监控运行 | retry/restart | analysis/后处理 | 最后更新 | 备注 |
| --- | --- | --- | --- | --- | --- | --- |
| aimd_nvt_gamma | done | done | doing | todo | 2026-03-26 | 当前 baseline；到监控运行为止基本做完，后续以守住稳定性为主 |
| geo_opt_periodic_gamma_ot | doing | done | todo | todo | 2026-03-26 | `inp` 还没完成科学性复核；除这点外，到监控运行为止基本做完 |
| geo_opt_crystal_kpoints | todo | doing | todo | todo | 2026-03-26 | 当前判断是“基本只要把输入文件科学性检查清楚，就可以正常跑起来并出数据” |
| geo_opt_slab_xy | todo | doing | todo | todo | 2026-03-26 | 当前判断是“基本只要把输入文件科学性检查清楚，就可以正常跑起来并出数据” |
| cell_opt_crystal_kpoints | todo | todo | todo | todo | 2026-03-26 | 下一阶段主任务；要在 `geo` 基础上把该补的、该检查的都补到 monitor / retry 为止 |
| aimd_npt_i_gamma | todo | todo | todo | todo | 2026-03-26 | 在 `cell_opt` 之后推进；同样涉及晶胞变化，可类比 `cell_opt` 设计 |
| aimd_nve_gamma | doing | doing | todo | todo | 2026-03-26 | 已有一定链路基础，但不是当前主线；只在相关改动波及时回看 |
| sp_periodic_gamma_ot | todo | doing | todo | todo | 2026-03-26 | 后置静态任务；等上游 `opt` / `aimd` 数据源更稳定后再系统收口 |
| sp_periodic_kpoints_smearing | todo | doing | todo | todo | 2026-03-26 | 后置静态任务；等上游 `opt` / `aimd` 数据源更稳定后再系统收口 |
| pdos_gamma_supercell | todo | doing | todo | todo | 2026-03-26 | 后置任务；很多场景属于上游任务之后的结果计算或后处理 |
| band_structure_kpath | todo | doing | todo | todo | 2026-03-26 | 后置任务；等主线结构和单点链路稳定后再系统收口 |
| vibrational_analysis_molecule | todo | doing | todo | todo | 2026-03-26 | 后置任务；等主线收稳和真实数据积累后再补强 analysis 深度 |

## 每日自动化应遵守的规则

每日清单文件约定：

1. 每日清单文件路径固定为 `docs/daily_todos/overviews/YYYY-MM/YYYY-MM-DD.md`
2. 每个可执行事项单独存为一个 item note：`docs/daily_todos/items/YYYY-MM/YYYY-MM-DD-T*.md`
3. item note 内每条记录都必须写 `status_targets`
4. `status_targets` 语法固定：
   - `project:P2`
   - `task:geo_opt_crystal_kpoints:输入科学性`
   - `task:cell_opt_crystal_kpoints:retry/restart`
5. 人工可填写字段固定：
   - `decision`：`do_today` / `not_today` / `later`
   - `confirmed`：`true` / `false`
   - `result_done` / `result_partial` / `result_blocked` / `result_skip`：四选一勾选
   - `synced`：`true` / `false`
6. item note frontmatter 中 `synced` 初始为 `false`
7. 夜间同步只根据 `confirmed = true` 且四个 `result_*` 中恰好有一个为 `true` 的 item note 更新这份状态表，并在成功后将 `synced` 设为 `true`
8. 同一天优先让每条 item 回写一个具体子项；不要让多条 item 同时回写同一个 summary 项目项

早上待办自动化应当：

1. 先读 `PROJECT_TASK_MASTER.md`，再读这份状态表
2. 严格遵循当前阶段顺序，先挑当前主阶段里状态为 `todo`、`doing` 或 `blocked` 的事项
3. 同一日优先聚焦同一个任务族，避免把上下文切得太碎
4. 若当前阶段同时存在“具体子项”和“summary 项”，优先生成具体子项
5. 生成或更新当日总览页 `docs/daily_todos/overviews/YYYY-MM/YYYY-MM-DD.md`
6. 为每个“今天建议做”的事项生成或更新对应 item note
7. 输出固定分区：
   - 今天建议做
   - 今天不要做
   - 需要人工确认
   - 如确认后下一步
8. 若 item note 已存在，尽量保留已人工填写的 `decision`、`confirmed`、`result_*`、`synced`、`note`
9. 不直接修改这份状态表

夜间状态同步自动化应当：

1. 读取当日 `docs/daily_todos/items/YYYY-MM/YYYY-MM-DD-T*.md`
2. 只处理 `confirmed = true` 且四个 `result_*` 中恰好有一个为 `true` 的事项
3. 更新对应的项目项或任务项状态：
   - `result_done = true` -> `done`
   - `result_partial = true` -> `doing`
   - `result_blocked = true` -> `blocked`
   - `result_skip = true` -> 保持原状态或按备注处理
4. 回写这份状态表的状态、日期和备注
5. 将已同步的 item note 的 `synced` 更新为 `true`
6. 不自动推导 summary 项，只同步 item 明确指向的目标
7. 不新增新的待办，只做状态同步
