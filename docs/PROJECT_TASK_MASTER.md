# AutoSimLab Project Task Master

这份总表是项目级固定检查框架。

用途：

- 固定“当前这条主线到底要核对什么”
- 让每日待办基于同一套标准生成，而不是每天重新发明 todo
- 把“功能已存在”和“已经完成人工校对/质量闭环”明确区分开

更新规则：

- 只有在项目范围、任务族、验收目标发生变化时才更新这份总表
- 日常推进不要改这里的结构，改状态请去 `PROJECT_TASK_STATUS.md`

## 全链路固定检查项

| check_id | 检查项 | 固定问题 | 通过标准 |
| --- | --- | --- | --- |
| G1 | 输入科学性 | 每个任务当前模板和默认参数是否科学合理，而不是仅仅能跑 | 关键物理/化学参数都有人工核对依据，且不把敏感参数伪装成默认真值 |
| G2 | run 跟踪映射 | run 当前到底依赖哪些输出文件判断进度、异常、完成、续跑 | 每个任务都能说清主文件、辅助文件、完成判据和异常判据 |
| G3 | monitor 指标匹配 | monitor 指标是否真的是这个任务最该看的指标 | 指标和任务目标一致，没有把 AIMD 指标套到 band/PDOS/振动等任务上 |
| G4 | restart 语义 | exact resume / warm restart / rerun 是否和真实文件契约一致 | 续跑级别、所需文件、文案说明完全一致，不夸大恢复能力 |
| G5 | 输出完备性 | 任务算完后，下游真正需要的文件有没有稳定产出 | 必需产物、可选产物、dashboard 可见产物都定义清楚 |
| G6 | analysis 质量 | analysis 产物是否对科研判断有用，而不是只有形式上的 summary | 每类任务至少有可读 summary、关键表格、最必要图像 |
| G7 | 真实输出兼容性 | parser / monitor 是否只对理想样例有效 | 每类任务至少有真实输出 fixture 或人工回放记录 |
| G8 | dashboard 展示闭环 | dashboard 是否能支撑人工判断“这次计算该不该继续” | run detail 能看到状态、原因、关键指标、关键产物和 analysis 摘要 |

## CP2K 任务固定检查矩阵

| task_id | 任务 | 当前定位 | 输入科学性人工重点 | run 跟踪主文件 | monitor 关键点 | 必需产物 | analysis / 后处理重点 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sp_periodic_gamma_ot | 周期大胞 Γ 点单点/取力（OT） | 大胞绝缘体、MOF、液体快照、缺陷超胞的单点/力 | OT 是否适用，是否误用于金属，小带隙体系是否应切换到 k 点 + smearing，自旋与元素覆盖是否明确 | `{PROJECT}.out`, `{PROJECT}-forces.dat`, `{PROJECT}.wfn` | 主输出新鲜度、fatal、SCF 收敛、最终波函数写出 | `.out`, `-forces.dat`, `.wfn`, `-wfn-history*` | 当前重点应是结果可交付性与后续下游接口；深入 analysis 可后置 |
| sp_periodic_kpoints_smearing | 周期小晶胞金属/小带隙单点（k 点 + smearing） | 金属、半金属、小带隙或必须显式 k 点的小晶胞单点/力 | k 点密度、smearing 类型和宽度、ADDED_MOS、磁性/自旋是否合理 | `{PROJECT}.out`, `{PROJECT}-forces.dat`, `{PROJECT}.wfn` | 主输出新鲜度、fatal、SCF 收敛、最终波函数写出 | `.out`, `-forces.dat`, `.wfn`, `-wfn-history*` | 当前重点应是参数与输出契约稳定；深入 analysis 可后置 |
| geo_opt_periodic_gamma_ot | 周期大胞 Γ 点几何优化 | 大胞绝缘体固定晶胞优化 | OT 适用性、MAX_FORCE 阈值、MAX_GEO_ITER、SCF 策略、是否错误用于金属 | `{PROJECT}.out`, `{PROJECT}-geo.extxyz`, `{PROJECT}-forces.xyz`, `{PROJECT}.restart` | 优化步数推进、力收敛、fatal、restart 新鲜度 | `.out`, `-geo.extxyz`, `-forces.xyz`, `.restart` | 能量-步数、最大力-步数、最终结构摘要是否足够支撑人工判断 |
| geo_opt_crystal_kpoints | 周期小晶胞晶体几何优化（k 点） | 非金属小晶胞固定晶胞优化 | k 点设置、是否需要 smearing、MAX_FORCE、SCF 稳定性 | `{PROJECT}.out`, `{PROJECT}-geo.extxyz`, `{PROJECT}-forces.xyz`, `{PROJECT}.restart` | 优化步数推进、力收敛、fatal、restart 新鲜度 | `.out`, `-geo.extxyz`, `-forces.xyz`, `.restart` | 与 geo opt 同族，但要确认 k 点版 summary 是否足够反映收敛质量 |
| cell_opt_crystal_kpoints | 晶胞 + 原子联合优化（k 点） | 3D 周期晶体 cell_opt | 晶胞自由度是否合理，应力阈值、体积变化、k 点与 SCF 稳定性 | `{PROJECT}.out`, `{PROJECT}-cellopt.extxyz`, `{PROJECT}-forces.xyz`, `{PROJECT}-cell.dat` | cell_opt 步数、力收敛、体积/应力演化、fatal | `.out`, `-cellopt.extxyz`, `-forces.xyz`, `-cell.dat` | 应提供体积、晶格常数、应力、最终结构变化等可直接判断的摘要 |
| geo_opt_slab_xy | 2D/slab 固定胞几何优化（XY 周期） | slab / 2D 结构固定胞优化 | 真空方向、PERIODIC XY、Poisson 求解、表面磁性/金属性、是否误用 cell_opt 思路 | `{PROJECT}.out`, `{PROJECT}-slab-geo.extxyz`, `{PROJECT}-forces.xyz`, `{PROJECT}.restart` | 优化步数推进、力收敛、fatal、restart 新鲜度 | `.out`, `-slab-geo.extxyz`, `-forces.xyz`, `.restart` | 应突出表面优化是否稳定、力是否真正收敛、结构是否出现异常漂移 |
| aimd_nvt_gamma | AIMD NVT（Γ 点大胞） | 大胞绝缘体 NVT AIMD | 系综是否合理，时间步长、目标温度、热浴参数、采样长度、是否误用于金属 | `{PROJECT}.out`, `{PROJECT}.ener`, `{PROJECT}-pos.extxyz`, `{PROJECT}-cell.dat` | MD 步数、温度、能量、fatal、输出新鲜度 | `.out`, `.ener`, `-pos.extxyz`, `-cell.dat`, `.restart`, `.wfn` | 温度稳定性、能量漂移、结构/体积演化、采样是否足够是重点 |
| aimd_npt_i_gamma | AIMD NPT_I（bulk 各向同性） | bulk 各向同性 NPT AIMD | NPT 是否真的合适，时间步长、温压耦合、压强设定、体积涨落是否合理 | `{PROJECT}.out`, `{PROJECT}.ener`, `{PROJECT}-pos.extxyz`, `{PROJECT}-cell.dat` | MD 步数、温度、体积、压力/应力趋势、fatal、输出新鲜度 | `.out`, `.ener`, `-pos.extxyz`, `-cell.dat`, `.restart`, `.wfn` | 除 AIMD 常规摘要外，还要突出体积与压力演化是否物理合理 |
| aimd_nve_gamma | AIMD NVE（Γ 点大胞） | 大胞绝缘体 NVE AIMD | 是否真的需要 NVE，时间步长、初始温度、SCF 精度、是否把 NVE 当成生产系综而不是质量检查 | `{PROJECT}.out`, `{PROJECT}.ener`, `{PROJECT}-pos.extxyz`, `{PROJECT}-cell.dat` | MD 步数、总能/守恒量漂移、SCF 健康度、fatal、输出新鲜度 | `.out`, `.ener`, `-pos.extxyz`, `-cell.dat`, `.restart`, `.wfn` | 重点应是总能/守恒量漂移、步时恶化和结构稳定性，而不是把温度偏离当成主判据 |
| pdos_gamma_supercell | Γ 点超胞 DOS/PDOS | 超胞或 Γ 点近似 DOS / PDOS | Γ 点近似是否成立，自旋和 smearing 是否合理，投影输出是否完整 | `{PROJECT}.out`, `{PROJECT}-DOS*`, `{PROJECT}.wfn` | 主输出新鲜度、fatal、SCF 收敛、PDOS 文件写出 | `.out`, `-DOS*`, `.wfn`, `-wfn-history*` | DOS/PDOS 文件完整性、费米能附近摘要、主要投影是否可读是重点 |
| band_structure_kpath | k 路径能带 | 周期晶体 band structure | k-path 是否正确，added bands / smearing / 自旋是否匹配体系 | `{PROJECT}.out`, `{PROJECT}.bs`, `{PROJECT}.wfn` | 主输出新鲜度、fatal、SCF 收敛、band 文件写出 | `.out`, `.bs`, `.wfn`, `-wfn-history*` | 应能给出 band gap、是否金属、关键能带图，且不能误读 k-path |
| vibrational_analysis_molecule | 分子/团簇振动分析 | 有限差分分子振动 | 电荷/多重度、是否在驻点、有限差分设置是否合理 | `{PROJECT}.out`, `{PROJECT}.molden`, `{PROJECT}.eig`, `{PROJECT}.Hessian` | 位移完成度、逐位移 SCF 收敛、能量对称性、虚频/零频、最终产物写出 | `.out`, `.molden`, `.eig`, `.Hessian`, `.wfn` | 重点是位移完整性、虚频判读、零模/强度合理性、热力学量是否可用 |

## 当前项目阶段的固定优先级

1. 先完成输入科学性、run 跟踪映射、monitor 指标匹配三件事
2. 再补输出完备性、真实输出回归和 analysis 深度
3. 暂不把重心放到跨软件扩张、复杂 UI 重构或自动写报告

## 当前工程专项优先项

| item_id | 专项 | 固定目标 | 通过标准 |
| --- | --- | --- | --- |
| P10 | 重新提交 / retry 闭环完善 | 把 `submit_failed` / `stalled` 之后的 `run retry -> approve -> resubmit / resume` 做成稳定操作链，而不是只能局部可用 | CLI / dashboard / worker 对 retry 的状态流转、文案、事件留痕、manifest provenance 和失败回滚行为一致，且至少有一组回归覆盖 |
| P11 | GEO_OPT 输入模板与 `inp` 契约复核 | 核对 `geo_opt` 的 preview、override、导出与最终 `input.inp` 是否一致，并把人工应确认的物理参数和默认值边界讲清楚 | `geo_opt` 的 render context、preview、导出的 `inp`、提交时实际输入与 dashboard 可编辑参数保持一致；关键 SCF / optimizer / 收敛阈值不出现“界面一套、最终文件另一套” |
| P12 | 基于 GEO_OPT 补齐 CELL_OPT 全链条 | 不只保留 cell_opt 模板，而是把 input、monitor、restart、analysis、dashboard why / summary 一起补成完整链路 | `cell_opt_crystal_kpoints` 的提交、轮询、live monitor、retry / restart、analysis 摘要和 dashboard 展示都有稳定闭环，并有针对性回归 |
| P13 | 自动化诊断与推荐调整层 | 在 `geo_opt` 的 `electronic + ionic` 证据层、以及 AIMD diagnostics 基础上，形成统一的“结论 + 推荐调整方向”生成层 | why 中能稳定输出结构化结论、优先级和下一步建议；无论采用规则脚本还是 AI API，都必须保留证据来源、避免空泛建议，并和现有 diagnostics 兼容 |
