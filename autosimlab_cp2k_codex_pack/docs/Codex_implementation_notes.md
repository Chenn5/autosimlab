# 给 Codex 的实现提示

## 最低可用版本（MVP）

先只实现以下 parser，就能跑通大部分监控：

- `file_exists`
- `file_glob_exists`
- `file_freshness`
- `cp2k_main_out`
- `extxyz_multiframe`
- `cp2k_xyz_forces`
- `cp2k_ener_table`
- `cp2k_cell_table`

之后再补：

- `cp2k_stress_table`
- `cp2k_pdos_text`
- `cp2k_bandstructure_text`
- `cp2k_cartesian_eigs`

## 监控状态机建议

- `FAILED`：发现 fatal marker
- `STALLED_HARD`：关键输出太久不刷新
- `STOP_RECOMMENDED`：命中 stop_if，但不一定说明程序崩了
- `RUNNING_WARN`：命中 warn_if
- `RUNNING_HEALTHY`：健康推进
- `FINISHED_OK`：主输出有正常结束标志，且无 fatal

## 为什么优先解析结构化文件

因为 `.out` 最容易受版本、编译选项、并行模式影响；  
而 `.ener`、`extxyz`、`forces.xyz`、`cell.dat` 这类文件更适合长期维护的自动化解析。

## 预警不要直接等于 kill

推荐策略：

- `warn_if`：发 UI 提示 / 钉钉 / 邮件
- `stop_if`：转成“建议终止”，由平台策略决定是否自动 kill
- `fatal`：直接判定失败

## 解析器测试建议

用最少 1 个真实输出样例给每个 parser 做回归测试：

- 成功样例
- 非收敛样例
- 被 walltime 截断样例
- restart 续跑样例
