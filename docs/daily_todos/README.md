# AutoSimLab Daily Todos

这个目录存放每日清单文件，文件名固定为：

- `YYYY-MM-DD.md`

用途：

- 早上 9:00 自动化在这里生成当天清单
- 白天人工填写 `decision` 和 `result`
- 夜里 00:00 自动化读取当天文件并同步更新 `../PROJECT_TASK_STATUS.md`

推荐流程：

1. 早上查看当天文件
2. 手动确认哪些今天做、哪些不做
3. 完成后在文件里填写 `result`
4. 等待夜里自动同步，或手动触发同步
