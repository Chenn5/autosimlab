---
date: YYYY-MM-DD
state: draft
sync_status: pending
source_master: docs/PROJECT_TASK_MASTER.md
source_status: docs/PROJECT_TASK_STATUS.md
---

# AutoSimLab Daily Todo - YYYY-MM-DD

说明：

- 早上自动化负责生成这份文件
- 你白天只需要填 `decision`、`result`、`note`
- 夜里 00:00 的状态同步自动化会根据这份文件更新 `PROJECT_TASK_STATUS.md`
- `sync_status` 约定：`pending` 表示尚未同步，`synced` 表示已完成夜间同步

## 今天建议做

| todo_id | status_targets | today_action | why_today | decision | result | note |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | task:aimd_nvt_gamma:输入科学性 | 例：核对 AIMD NVT 的时间步长、温度和热浴参数是否合理 | 例：当前优先级高且尚未完成人工校对 | do_today / not_today / later | done / partial / blocked / skip |  |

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

- 只同步 `今天建议做` 表格中已填写 `result` 的行
- `status_targets` 可以同时指向多个状态位，用英文逗号分隔
- 若 `result = done`，对应状态更新为 `done`
- 若 `result = partial`，对应状态更新为 `doing`
- 若 `result = blocked`，对应状态更新为 `blocked`
- 若 `result = skip`，默认不改状态，只把备注作为参考
