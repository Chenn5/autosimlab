# AutoSimLab Daily Todos

这个目录存放每日清单文件，采用“固定入口 + 按月份分桶”的结构：

- `overviews/YYYY-MM/YYYY-MM-DD.md`
- `items/YYYY-MM/YYYY-MM-DD-T*.md`
- `autosimlab_daily_todo_items.base`

用途：

- 早上 9:00 自动化生成当天总览页和 item notes
- 白天在 Obsidian 里主要通过 `.base` 视图点选 checkbox
- 夜里 00:00 自动化读取 item notes 并同步更新 `../PROJECT_TASK_STATUS.md`

推荐流程：

1. 早上查看当天总览页 `overviews/YYYY-MM/YYYY-MM-DD.md`
2. 在 `autosimlab_daily_todo_items.base` 里筛选和编辑当天 item
3. 在 `Done / Partial / Blocked / Skip` 四列里只勾一个
4. 完成后把确认无误的项设为 `confirmed = true`
5. `synced` 列由夜间同步自动勾选
6. 等待夜里自动同步，或手动触发同步
