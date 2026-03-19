---
date: YYYY-MM-DD
state: draft
source_master: docs/PROJECT_TASK_MASTER.md
source_status: docs/PROJECT_TASK_STATUS.md
items_base: docs/daily_todos/autosimlab_daily_todo_items.base
---

# AutoSimLab Daily Todo - YYYY-MM-DD

说明：

- 早上自动化负责生成这份总览页，并为每个“今天建议做”事项生成单独的 item note
- 白天主要在 `.base` 视图里勾选 `Done / Partial / Blocked / Skip` 和 `confirmed`
- 夜里 00:00 的状态同步自动化会根据 item note 更新 `PROJECT_TASK_STATUS.md`
- 数据库视图文件：`docs/daily_todos/autosimlab_daily_todo_items.base`
- 总览页放在 `docs/daily_todos/overviews/YYYY-MM/`
- item notes 放在 `docs/daily_todos/items/YYYY-MM/`

## 今天建议做

| todo_id | item_note | today_action | why_today |
| --- | --- | --- | --- |
| T1 | `[[daily_todos/items/YYYY-MM/YYYY-MM-DD-T1]]` | 例：核对 AIMD NVT 的时间步长、温度和热浴参数是否合理 | 例：当前优先级高且尚未完成人工校对 |

## 今天不要做

| item | reason | confirmed |
| --- | --- | --- |
| 例：跨软件扩张 | 当前阶段应先把 CP2K 任务质量闭环做深 | yes / no |

## 需要人工确认

| question | answer |
| --- | --- |
| 例：是否本周优先 AIMD 而不是 band/PDOS |  |

## 如确认后下一步

- 例：若今天完成 AIMD 输入科学性校对，下一步更新 `PROJECT_TASK_STATUS.md` 中对应单元格为 `done`

## 夜间同步规则

- 只同步 item note 中 `confirmed = true` 且四个 `result_*` 中恰好有一个为 `true` 的记录
- `status_targets` 可以同时指向多个状态位
- 若 `result_done = true`，对应状态更新为 `done`
- 若 `result_partial = true`，对应状态更新为 `doing`
- 若 `result_blocked = true`，对应状态更新为 `blocked`
- 若 `result_skip = true`，默认不改状态，只把备注作为参考
