# AutoSimLab Project Task Status

这份状态表只记录推进状态，不改固定检查框架。

说明：

- 这里的状态表示“人工校对/质量闭环”的完成度，不等于“功能是否已经接入”
- 每完成一次明确工作后，更新状态、日期、备注
- 允许的状态值：`todo` / `doing` / `blocked` / `done` / `skip`

## 项目级状态

| item_id | 项目项 | 状态 | 最后更新 | 备注 |
| --- | --- | --- | --- | --- |
| P0 | 全链路主骨架打通 | done | 2026-03-23 | submit -> monitor -> restart -> analysis 骨架已通；已新增 AIMD NVE 全链条并补强振动监控链路 |
| P1 | 建立固定任务总表 | done | 2026-03-19 | 已建立固定检查框架 |
| P2 | 建立动态状态表 | done | 2026-03-19 | 作为每日待办生成依据 |
| P3 | 12 个现有 CP2K 任务输入科学性人工校对 | todo | 2026-03-23 | 任务总数已增至 12；NVE 默认参数和 VIB 阈值仍待人工科学复核 |
| P4 | 12 个现有 CP2K 任务 run 跟踪文件映射核对 | done | 2026-03-23 | 已完成 aimd_nvt_gamma 的 run 跟踪链路核对；主文件、辅助文件与完成/异常/续跑判据已在 2026-03-23 T1 留痕 |
| P5 | 12 个现有 CP2K 任务 monitor 指标匹配核对 | done | 2026-03-23 | 已完成 aimd_nvt_gamma 的 monitor 指标匹配核对；MD 步数、温度、能量、fatal 与新鲜度指标已在 2026-03-23 T2 留痕 |
| P6 | 12 个现有 CP2K 任务输出完备性核对 | doing | 2026-03-23 | NVE 必需产物、VIB 关键产物和 dashboard 可见产物已补齐，尚未全量人工核对 |
| P7 | 真实 CP2K 输出 fixture / 人工回放样本库 | todo | 2026-03-23 | synthetic fixtures 持续增加，但真实输出样本库仍不足；优先覆盖 AIMD、geo opt、band、PDOS、振动 |
| P8 | analysis / postprocessing 第二阶段设计 | doing | 2026-03-23 | 已补 NVE 分析接入与 VIB 结构化诊断；系统化第二阶段设计仍待整理 |
| P9 | dashboard 人工判断闭环核对 | todo | 2026-03-19 | 看是否足够支撑继续/停算/续跑判断 |
| P10 | 重新提交 / retry 闭环完善 | todo | 2026-03-24 | 明日优先检查 `run retry -> approve -> resubmit / resume` 在 CLI、dashboard、事件留痕和 provenance 上是否真闭环 |
| P11 | GEO_OPT 输入模板与 `inp` 契约复核 | todo | 2026-03-24 | 明日优先核对 `geo_opt` preview、override、导出与最终 `input.inp` 的一致性，以及关键 SCF / optimizer / 收敛参数边界 |
| P12 | 基于 GEO_OPT 补齐 CELL_OPT 全链条 | todo | 2026-03-24 | 明日优先把 `cell_opt_crystal_kpoints` 从“有模板”推进到 input / monitor / restart / analysis / dashboard why 全链条闭环 |
| P13 | 自动化诊断与推荐调整层 | todo | 2026-03-24 | 明日优先整理 `geo_opt` 的 `electronic + ionic` 与 AIMD diagnostics 如何汇总成 why 里的最终结论和推荐调整方向，可评估规则脚本或 AI API 接入 |

## 任务审计状态

说明：

- 下面五列分别表示：输入科学性 / run 跟踪 / 指标匹配 / 输出完备 / analysis
- 初始状态统一从 `todo` 开始；完成审计后再改状态

| task_id | 输入科学性 | run 跟踪 | 指标匹配 | 输出完备 | analysis | 最后更新 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sp_periodic_gamma_ot | todo | todo | todo | todo | todo | 2026-03-19 | 单点/取力，重点先核对 OT 适用性和输出契约 |
| sp_periodic_kpoints_smearing | todo | todo | todo | todo | todo | 2026-03-19 | 重点先核对 k 点、smearing、ADDED_MOS |
| geo_opt_periodic_gamma_ot | todo | todo | todo | todo | todo | 2026-03-24 | 除优化收敛和 restart 契约外，明日优先补 `geo_opt inp` 渲染、preview、override 与最终输入文件一致性复核 |
| geo_opt_crystal_kpoints | todo | todo | todo | todo | todo | 2026-03-19 | 与 k 点优化相关的监控和 summary 需重点复查 |
| cell_opt_crystal_kpoints | todo | todo | todo | todo | todo | 2026-03-24 | 明日优先基于已成型的 `geo_opt` electronic / ionic / why 链路，把 `cell_opt` 的 input / monitor / restart / analysis 闭环补完整 |
| geo_opt_slab_xy | todo | todo | todo | todo | todo | 2026-03-19 | 重点是 slab 特有物理假设与输出契约 |
| aimd_nvt_gamma | todo | done | done | todo | todo | 2026-03-23 | 已完成 run 跟踪与指标匹配核对；对应结论已按 2026-03-23 T1/T2 同步 |
| aimd_npt_i_gamma | todo | todo | todo | todo | todo | 2026-03-19 | 重点核对温压耦合、体积/压力相关指标 |
| aimd_nve_gamma | todo | doing | doing | doing | doing | 2026-03-23 | 已新增全链条；需人工复核 NVE 默认参数、总能漂移判据与生产使用边界 |
| pdos_gamma_supercell | todo | todo | todo | todo | todo | 2026-03-19 | 重点核对 DOS/PDOS 文件写出和解析链路 |
| band_structure_kpath | todo | todo | todo | todo | todo | 2026-03-19 | 重点核对 k-path、band 文件和 gap 摘要 |
| vibrational_analysis_molecule | todo | doing | doing | doing | doing | 2026-03-23 | 已补位移进度、逐位移 SCF、能量对称性、虚频/热力学监控；仍待人工复核物理阈值与最终 summary 深度 |

## 每日自动化应遵守的规则

每日清单文件约定：

1. 每日清单文件路径固定为 `docs/daily_todos/overviews/YYYY-MM/YYYY-MM-DD.md`
2. 每个可执行事项单独存为一个 item note：`docs/daily_todos/items/YYYY-MM/YYYY-MM-DD-T*.md`
3. item note 内每条记录都必须写 `status_targets`
4. `status_targets` 语法固定：
   - `project:P3`
   - `task:aimd_nvt_gamma:输入科学性`
5. 人工可填写字段固定：
   - `decision`：`do_today` / `not_today` / `later`
   - `confirmed`：`true` / `false`
   - `result_done` / `result_partial` / `result_blocked` / `result_skip`：四选一勾选
   - `synced`：`true` / `false`
6. item note frontmatter 中 `synced` 初始为 `false`
7. 夜间同步只根据 `confirmed = true` 且四个 `result_*` 中恰好有一个为 `true` 的 item note 更新这份状态表，并在成功后将 `synced` 设为 `true`

早上待办自动化应当：

1. 先读固定任务总表，再读这份状态表
2. 优先挑选状态为 `todo` 或 `blocked` 的高优先级事项
3. 同一日优先聚焦一个任务族，避免切得太碎
4. 生成或更新当日总览页 `docs/daily_todos/overviews/YYYY-MM/YYYY-MM-DD.md`
5. 为每个“今天建议做”的事项生成或更新对应 item note
6. 输出固定分区：
   - 今天建议做
   - 今天不要做
   - 需要人工确认
   - 如确认后下一步
7. 若 item note 已存在，尽量保留已人工填写的 `decision`、`confirmed`、`result_*`、`synced`、`note`
8. 不直接修改这份状态表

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
6. 不新增新的待办，只做状态同步
