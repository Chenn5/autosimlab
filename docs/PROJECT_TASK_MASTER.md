# AutoSimLab Project Task Master

这份总表用于固定 2026-03-26 之后这一轮开发主线，不记录日常推进细节。

用途：

- 固定“现在先做什么，后做什么”，避免每天重新排优先级
- 让 `daily_todos` 能围绕同一条主线持续生成，而不是来回切任务族
- 把“代码里已有雏形”和“已经完成本轮验收口径”明确区分开

更新规则：

- 只有当开发主线顺序、任务族边界或阶段验收口径变化时才更新这里
- 日常状态推进只改 `PROJECT_TASK_STATUS.md`

## 当前开发主线

1. 先把 `aimd_nvt_gamma` 作为当前 live-monitor baseline 保持稳定
2. 立即收掉三个 `geo` 任务：
   - `geo_opt_periodic_gamma_ot`
   - `geo_opt_crystal_kpoints`
   - `geo_opt_slab_xy`
   当前目标不是再扩功能，而是把 `inp` 输入文件的科学性和人工确认边界检查清楚，让这三个任务能放心跑到监控、稳定出数据
3. 在 `geo` 经验基础上做 `cell_opt_crystal_kpoints`
   目标做到：输入、监控运行、retry / restart 都补齐并检查一遍
4. 然后做 `aimd_npt_i_gamma`
   它同样涉及晶胞变化，优先复用 `cell_opt` 的思路，而不是另起一套链路
5. 再做其他静态任务和后处理型任务
   这些任务大多发生在 `aimd` 或 `opt` 之后，不抢当前主线
6. 再做 ML 辅助 MD 及其后续链条
   包括 `deepmd`、`gpumd` 等相关下游流程
7. 先在真实数据逐步跑出来之后，把 analysis / postprocessing 做完整
8. 最后基于真实监控数据，把准确的自动诊断结果和推荐修改做出来
   这一步不是泛泛生成“建议”，而是要让系统能根据 monitor 证据给出可信的诊断结论、修改方向和对应依据

## 固定验收维度

| check_id | 检查项 | 当前阶段最关心的问题 | 通过标准 |
| --- | --- | --- | --- |
| A1 | 输入科学性 | 当前模板、默认值、override 和最终 `input.inp` 是否科学合理，而不是只是“能跑” | 关键物理参数、SCF / 优化器参数、结构块和任务边界都有人工可解释依据；敏感参数留在 `required_human_confirmation`，不伪装成默认真值 |
| A2 | 到监控运行 | 任务是否已经能从 render / submit / poll 走到 live monitor，并稳定看到任务真正该看的指标 | dashboard / worker 能稳定读到进度、健康状态、异常原因和关键文件，不把别的任务族指标硬套进来 |
| A3 | retry / restart | 任务在 `stalled`、失败或人工重试后，是否有真实可用的恢复语义 | `retry`、`resume`、`rerun` 的边界、所需文件和 provenance 一致，不夸大恢复能力 |
| A4 | 稳定出数据 | 任务算完以后，下游真正需要的文件是否稳定产出 | 必需产物、可选产物、dashboard 可见产物和后续任务入口都说得清楚 |
| A5 | analysis / 后处理 | 结果是否能被科研判断真正消费，而不只是有个 summary 占位 | 每类任务至少有可读 summary，必要时补表格、曲线和关键结论字段 |
| A6 | dashboard 人工判断闭环 | 操作者是否能根据页面信息判断“继续、停算、重试、下游接着算什么” | run detail 能看见结论、证据、推荐动作和关键产物，不依赖读源码猜系统在想什么 |
| A7 | 真实数据反哺 | 规则是否只对理想 fixture 有效 | 关键任务族最终都要有真实输出样本或人工回放证据，analysis 完整化以前尤其要补这层 |
| A8 | 自动诊断与推荐修改 | 系统能否基于监控证据给出准确、可执行的诊断和修改建议，而不是空泛提示 | 诊断结论、证据来源、推荐修改和适用边界能一一对应，且优先建立在真实监控数据而不是想象场景上 |

## 分阶段任务总表

| phase_id | 阶段 | 范围 | 当前阶段完成线 | 暂不展开 |
| --- | --- | --- | --- | --- |
| M0 | AIMD NVT baseline | `aimd_nvt_gamma` | 保持 `aimd_nvt_gamma` 到监控运行这条基线稳定，可作为后续对照任务 | 不在这一阶段扩到全部 AIMD 分析 |
| M1 | GEO 三任务收口 | `geo_opt_periodic_gamma_ot`、`geo_opt_crystal_kpoints`、`geo_opt_slab_xy` | 逐个检查 `inp` 科学性和人工确认边界；检查通过后，把它们视为“可以稳定跑到监控并出数据” | 不在 GEO 还没收口时切去 `cell_opt`、`aimd_npt_i_gamma` 或静态任务族 |
| M2 | CELL_OPT 全链条 | `cell_opt_crystal_kpoints` | 基于 GEO 已收口的经验，把输入、monitor、retry / restart 全补齐并回看一遍 | 不提前追求完整 analysis 深度 |
| M3 | AIMD NPT_I 全链条 | `aimd_npt_i_gamma` | 补齐从输入到 monitor / retry 的闭环，重点处理晶胞变化相关证据 | 不把它和普通固定胞 AIMD 混成一套诊断 |
| M4 | 其他静态与后处理任务 | `sp_*`、`pdos_*`、`band_*`、`vibrational_*` 等 | 在 `opt` / `aimd` 主线稳定之后，再逐个把后续任务链路做成稳定闭环 | 不抢在主线数据源还不稳时提前做深分析 |
| M5 | ML 辅助 MD 下游 | `deepmd`、`gpumd` 等相关流程 | 把 ML-MD 的后续计算链条串起来，而不是只停留在单点接入 | 不在 CP2K 主线未稳定前分散注意力 |
| M6 | analysis 完整化 | 全任务族 | 在真实数据有积累后，把 summary、表格、图和结论层补完整 | 不在缺真实数据时先做“看起来完整”的分析壳子 |
| M7 | 监控驱动的自动诊断与推荐修改 | 全任务族，优先 `geo` / `cell_opt` / `aimd` | 基于真实 monitor 数据，把诊断结论、证据映射和推荐修改做准确 | 不在真实监控证据不足时提前堆空泛规则 |

## CP2K 近期任务落点

| task_id | 当前阶段定位 | 最近完成线 | 现在必须检查什么 | 明确后置什么 |
| --- | --- | --- | --- | --- |
| aimd_nvt_gamma | 当前 baseline | 到监控运行保持稳定 | 保持现有 live-monitor 证据链不回退 | 深分析与更细 restart 细节可后置 |
| geo_opt_periodic_gamma_ot | GEO 三任务之一，最先收口 | 把 `inp` 科学性彻底核清 | OT 适用边界、`MAX_FORCE`、`MAX_GEO_ITER`、SCF 设定、preview / override / export / 最终 `input.inp` 是否同源 | analysis 深挖后置 |
| geo_opt_crystal_kpoints | GEO 三任务之一 | 把 `inp` 科学性核清后稳定出数据 | k 点、是否需要 smearing、SCF 稳定性、固定晶胞优化边界、人工确认项 | retry / analysis 后置到 `cell_opt` 之后 |
| geo_opt_slab_xy | GEO 三任务之一 | 把 `inp` 科学性核清后稳定出数据 | `PERIODIC XY`、真空方向、Poisson / 偶极处理、表面磁性 / 金属性、固定胞边界 | retry / analysis 后置到 `cell_opt` 之后 |
| cell_opt_crystal_kpoints | GEO 之后的下一阶段核心任务 | 补齐 monitor + retry / restart | 晶胞自由度、体积 / 应力证据、restart 语义、dashboard 应看到的结论 | 深 analysis 后置 |
| aimd_npt_i_gamma | `cell_opt` 之后的主任务 | 补齐 monitor + retry / restart | 温压耦合、体积与压力演化、restart 证据、与 `cell_opt` 的类比和差异 | 深 analysis 后置 |
| aimd_nve_gamma | 已有一定基础，但不是当前主线 | 不回退现有接入 | 只在相关改动影响它时做回归关注 | 单独扩展优先级后置 |
| sp_periodic_gamma_ot | 后置静态任务 | 等上游结构 / 轨迹稳定后再系统收口 | 到那时再检查 OT 单点边界和输出契约 | 当前不抢主线 |
| sp_periodic_kpoints_smearing | 后置静态任务 | 等上游结构 / 轨迹稳定后再系统收口 | 到那时再检查 k 点、smearing、输出契约 | 当前不抢主线 |
| pdos_gamma_supercell | 后置静态 / 后处理任务 | 等上游数据稳定后再系统收口 | 到那时再检查 DOS / PDOS 文件和投影完整性 | 当前不抢主线 |
| band_structure_kpath | 后置静态 / 后处理任务 | 等上游数据稳定后再系统收口 | 到那时再检查 k-path、band 文件和 gap 摘要 | 当前不抢主线 |
| vibrational_analysis_molecule | 后置分析任务 | 等结构优化主线稳定后再系统收口 | 到那时再检查有限差分设置、位移进度和产物 | 当前不抢主线 |

## 当前阶段固定原则

1. 先按阶段顺序推进，不在 `M1` 没收口前切去 `M2` 之后的主线
2. `geo` 阶段优先做输入科学性和人工确认边界，不把时间先花在深分析上
3. `cell_opt` 和 `aimd_npt_i_gamma` 尽量复用 `geo` 已经收口的诊断、why 和证据结构
4. 静态任务、ML-MD 和完整 analysis 都建立在前面真实数据源稳定之后
5. 自动诊断和推荐修改要后置到真实监控数据积累之后，优先追求“准确可执行”，不追求先把话说满

## 每日待办生成原则

1. 早上先读这份总表，再读 `PROJECT_TASK_STATUS.md`
2. 同一天优先聚焦同一个任务族或同一个阶段，不来回切上下文
3. 在 `M1` 阶段优先生成三个 `geo` 任务各自的 item，不先生成跨任务族 summary item
4. 当一个阶段的具体子项都同步完成后，下一天再生成下一阶段的交接或 summary item
