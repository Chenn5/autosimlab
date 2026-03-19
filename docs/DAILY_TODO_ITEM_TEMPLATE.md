---
project: AutoSimLab
todo_date: YYYY-MM-DD
todo_id: T1
task_family: aimd
task_id: aimd_nvt_gamma
audit_type: 输入科学性
priority: high
status_targets:
  - project:P3
  - task:aimd_nvt_gamma:输入科学性
decision: do_today
confirmed: false
result_done: false
result_partial: false
result_blocked: false
result_skip: false
synced: false
note:
source_daily_note: docs/daily_todos/overviews/YYYY-MM/YYYY-MM-DD.md
---

# AutoSimLab Todo Item - YYYY-MM-DD T1

## Today Action

核对 `aimd_nvt_gamma` 的输入科学性：系综是否合理、时间步长、目标温度、热浴参数、采样长度、是否误用于金属体系。

## Why Today

`aimd_nvt_gamma` 是当前优先级最高的任务族之一，而且输入科学性是第一优先级。

## Manual Update

- `decision`: `do_today` / `not_today` / `later`
- `confirmed`: `true` / `false`
- `result_done` / `result_partial` / `result_blocked` / `result_skip`: 四选一勾选
- `synced`: 夜间同步成功后会变成 `true`
- `note`: 短备注可直接写到 frontmatter；长备注再写到下面正文里

## Note

- 在这里补充人工确认结果、风险、结论或后续动作。
