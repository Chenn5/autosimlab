# 启动与续跑契约

## 1. 目录隔离

建议 **一个任务一个工作目录**，避免：

- 多次重投覆盖 `.wfn`
- 多个任务共享 `{{PROJECT}}` 产生文件冲突
- `restart-history` 混入不同任务

## 2. 主输出绑定

启动器应固定：

```bash
cp2k.popt -i rendered.inp -o ${PROJECT}.out
```

不要把主输出完全交给 CP2K 自己决定。

## 3. 首次提交

- `SCF_GUESS` 默认统一渲染为 `RESTART`
- `WFN_RESTART_FILE_NAME` 默认统一写为 `{{PROJECT}}.wfn`
- 若 fresh run 时目标 `.wfn` 尚不存在，则由 CP2K 自行回退到原子初猜
- `EXT_RESTART` 留空

## 4. 精确续跑（exact_resume）

用于 GEO_OPT / CELL_OPT / AIMD：

- 渲染顶层：
  ```ini
  &EXT_RESTART
    RESTART_FILE_NAME {{PROJECT}}.restart
  &END EXT_RESTART
  ```
- 在 `DFT` 段加入：
  ```ini
  WFN_RESTART_FILE_NAME {{PROJECT}}.wfn
  ```
- 把：
  ```ini
  SCF_GUESS RESTART
  ```

- 非 AIMD 默认只使用主 `{{PROJECT}}.restart` 做精确续跑，不启用 `restart-history*`
- AIMD 默认保留 `restart-history*`，可按历史步数恢复
- 使用 `restart-history*` 恢复时不注入 `WFN_RESTART_FILE_NAME`

## 5. 暖启动重投（warm_restart_only）

用于 SP / PDOS / BAND 等：

- 不加 `EXT_RESTART`
- 只设置：
  ```ini
  WFN_RESTART_FILE_NAME {{PROJECT}}.wfn
  SCF_GUESS RESTART
  ```

## 6. 任务级重跑（rerun_only）

用于本包里的 `vibrational_analysis_molecule`：

- 不假定有可靠的“继续上一次位移点”的能力
- 从同一优化几何重新跑整套有限差分任务
- 仅复用 `{{PROJECT}}.wfn` 缩短每个位移点的 SCF

## 7. 续跑前检查顺序

1. `{{PROJECT}}.restart` 是否存在且最近更新
2. 若该任务是 AIMD，再检查 `restart-history*`
3. `{{PROJECT}}.wfn` 是否存在
4. 若 1/2 都缺失但轨迹文件存在，回退到“最后一帧几何 + wfn 暖启动”
