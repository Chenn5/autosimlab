# 任务—监控—续跑一览表

| task_id | 任务 | 关键输出 | 首要监控指标 | 续跑级别 |
|---|---|---|---|---|
| `sp_periodic_gamma_ot` | 周期大胞 Γ 点单点/取力（OT） | {{PROJECT}}.out, {{PROJECT}}-forces.dat, {{PROJECT}}.wfn | out_freshness, fatal_markers, scf_convergence, final_wfn_written | `warm_restart_only` |
| `sp_periodic_kpoints_smearing` | 周期小晶胞金属/小带隙单点（k 点 + smearing） | {{PROJECT}}.out, {{PROJECT}}-forces.dat, {{PROJECT}}.wfn | out_freshness, fatal_markers, scf_convergence, final_wfn_written | `warm_restart_only` |
| `geo_opt_periodic_gamma_ot` | 周期大胞 Γ 点几何优化 | {{PROJECT}}.out, {{PROJECT}}-geo.extxyz, {{PROJECT}}-forces.xyz, {{PROJECT}}.restart | out_freshness, fatal_markers, opt_step_progress, force_convergence | `exact_resume` |
| `geo_opt_crystal_kpoints` | 周期小晶胞晶体几何优化（k 点） | {{PROJECT}}.out, {{PROJECT}}-geo.extxyz, {{PROJECT}}-forces.xyz, {{PROJECT}}.restart | out_freshness, fatal_markers, opt_step_progress, force_convergence | `exact_resume` |
| `cell_opt_crystal_kpoints` | 晶胞 + 原子联合优化（k 点） | {{PROJECT}}.out, {{PROJECT}}-cellopt.extxyz, {{PROJECT}}-forces.xyz, {{PROJECT}}-cell.dat | out_freshness, fatal_markers, cellopt_step_progress, force_convergence | `exact_resume` |
| `geo_opt_slab_xy` | 2D/slab 固定胞几何优化（XY 周期） | {{PROJECT}}.out, {{PROJECT}}-slab-geo.extxyz, {{PROJECT}}-forces.xyz, {{PROJECT}}.restart | out_freshness, fatal_markers, opt_step_progress, force_convergence | `exact_resume` |
| `aimd_nvt_gamma` | AIMD NVT（Γ 点大胞） | {{PROJECT}}.out, {{PROJECT}}.ener, {{PROJECT}}-pos.extxyz | out_freshness, ener_freshness, fatal_markers, md_step_progress | `exact_resume` |
| `aimd_npt_i_gamma` | AIMD NPT_I（bulk 各向同性） | {{PROJECT}}.out, {{PROJECT}}.ener, {{PROJECT}}-pos.extxyz, {{PROJECT}}-cell.dat | out_freshness, ener_freshness, fatal_markers, md_step_progress | `exact_resume` |
| `aimd_nve_gamma` | AIMD NVE（Γ 点大胞） | {{PROJECT}}.out, {{PROJECT}}.ener, {{PROJECT}}-pos.extxyz | out_freshness, ener_freshness, fatal_markers, md_step_progress | `exact_resume` |
| `pdos_gamma_supercell` | Γ 点超胞 DOS/PDOS | {{PROJECT}}.out, {{PROJECT}}.wfn, {{PROJECT}}-DOS* | out_freshness, fatal_markers, scf_convergence, pdos_files_written | `warm_restart_only` |
| `band_structure_kpath` | k 路径能带 | {{PROJECT}}.out, {{PROJECT}}.bs, {{PROJECT}}.wfn | out_freshness, fatal_markers, scf_convergence, band_file_written | `warm_restart_only` |
| `vibrational_analysis_molecule` | 分子/团簇振动分析 | {{PROJECT}}.out, {{PROJECT}}.molden, {{PROJECT}}.eig, {{PROJECT}}.Hessian | out_freshness, fatal_markers, scf_convergence, final_artifacts_written | `rerun_only` |
