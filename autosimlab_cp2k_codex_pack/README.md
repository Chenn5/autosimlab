# AutoSimLab × CP2K Codex 落地包

这是一套面向 **AutoSimLab / Codex 自动化落地** 的 CP2K 任务包，目标是把：

1. **输入模板**  
2. **运行期监控指标**  
3. **重启策略**  
4. **后处理/作图产物**  
5. **机读 schema / parser contract / 决策规则**

一起交给实现层，避免只给 `.inp` 模板却没有监控、续跑和分析约束。

## 目录结构

- `templates/`：每个任务一个几乎完整可运行的 CP2K `.inp.j2` 模板
- `task_specs/`：每个任务的机读 YAML 规范
- `catalog/`：解析器契约、状态聚合规则、重启级别和任务清单
- `schemas/`：`task_spec` 的 JSON Schema
- `fragments/`：可插拔的常用片段（如 `EXT_RESTART`、`DFTD3(BJ)`）
- `docs/`：给 Codex/工程实现看的说明文档
- `examples/`：渲染上下文示例

## 已覆盖任务

- `sp_periodic_gamma_ot`：周期大胞 Γ 点单点/取力（OT）
- `sp_periodic_kpoints_smearing`：周期小晶胞金属/小带隙单点（k 点 + smearing）
- `geo_opt_periodic_gamma_ot`：周期大胞 Γ 点几何优化
- `geo_opt_crystal_kpoints`：周期小晶胞晶体几何优化（k 点）
- `cell_opt_crystal_kpoints`：晶胞 + 原子联合优化（k 点）
- `geo_opt_slab_xy`：2D/slab 固定胞几何优化（XY 周期）
- `aimd_nvt_gamma`：AIMD NVT（Γ 点大胞）
- `aimd_npt_i_gamma`：AIMD NPT_I（bulk 各向同性）
- `aimd_nve_gamma`：AIMD NVE（Γ 点大胞）
- `pdos_gamma_supercell`：Γ 点超胞 DOS/PDOS
- `band_structure_kpath`：k 路径能带
- `vibrational_analysis_molecule`：分子/团簇振动分析

## 设计原则

- **一个任务 = 一个模板 + 一个 task spec**
- **结构文件来源外置**：`CELL/COORD/KIND` 等由 cif -> internal structure pipeline 生成
- **关键物理参数必须人工确认**：如 `CHARGE`、`MULTIPLICITY`、`UKS`、`CUTOFF_RY`、`REL_CUTOFF_RY`、`EPS_SCF`、`MD_STEPS`、`TIMESTEP_FS`、`TEMPERATURE_K`、`PRESSURE_BAR`
- **所有长任务都强制产出可监控输出**：`.out`、`.ener`、`trajectory`、`restart`、`wfn`
- **对不同任务明确区分**：
  - `exact_resume`：依赖 `{PROJECT}.restart`
  - `warm_restart_only`：依赖 `{PROJECT}.wfn`
  - `rerun_only`：整任务重跑，只复用 `wfn`

## 启动器契约（非常重要）

CP2K 的主输出 `.out` **不建议只依赖输入文件来命名**。  
常规提交器应采用：

```bash
cp2k.popt -i input.inp -o ${PROJECT}.out
```

这样 Codex 才能稳定地把主日志视为统一入口文件。

## Codex 实现顺序建议

1. 读取 `catalog/task_catalog.yaml`
2. 按任务类型选中 `task_specs/<task_id>.yaml`
3. 将结构生成层提供的 `CELL/COORD/KIND` 和用户确认参数渲染进 `templates/*.inp.j2`
4. 提交时强制绑定主输出到 `{PROJECT}.out`
5. monitor 读取 `outputs.files` 和 `monitoring.metrics`
6. 如果需要续跑，按 `restart.resume_level` 和 `restart.how_to_render` 改写模板变量
7. 作业结束后执行 `post_analysis` 中的表格和图

## 版本建议

建议把这个落地包视为 **v1 contract**。  
真正上线前，请用你们本地 CP2K 编译版本的真实输出做一次 parser 校准，尤其是：

- `cp2k_main_out`
- `cp2k_bandstructure_text`
- `cp2k_pdos_text`
- `cp2k_cartesian_eigs`


## 新增：Codex 全链条开发说明

- `docs/Codex_fullchain_development_guide.md`：如何让 Codex 基于本包完成结构导入、任务路由、模板渲染、提交、监控、续跑、后处理的端到端开发
- `docs/Codex_prompt_playbook.md`：可直接复制给 Codex 的提示词剧本
- `skills/autosimlab-cp2k/SKILL.md`：可作为 Codex skill 使用的说明文件
