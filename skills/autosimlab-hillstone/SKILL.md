---
name: autosimlab-hillstone
description: 单独控制 AutoSimLab 项目的 Hillstone Docker SCVPN 连接、断开、状态巡检与整套 Stop 流程。适用于 docker compose-backed Hillstone profile，支持直接拉起共享 `hillstone` VPN、在需要时用 `autosimlab-net ensure <target>` 做特定集群可达性检查、用 `autosimlab-net down hillstone` 关闭容器但保留 Docker image，以及 `Stop AutoSimLab.command` 一次性停止 dashboard、worker 和 launcher。
---

# 何时使用

当用户想做下面这些事情时，使用这个 skill：

- 打开或连接 Hillstone
- 关闭或断开 Hillstone
- 只停 Hillstone 容器，不动 Docker image
- 检查 Hillstone / VPN 状态
- 区分“只关 VPN”和“整套 AutoSimLab 一起停”
- 解释 socks5 代理、`ensure`、launcher 空闲超时、`Stop AutoSimLab.command` 的行为

# 工作区约束

- 默认当前工作目录就是 AutoSimLab 仓库；至少应能看到 `scripts/autosimlab-net` 和 `Stop AutoSimLab.command`
- 优先使用仓库内的 `.venv/bin/python`；不存在时再回退到 `python3`

# 标准动作

- 打开共享 Hillstone VPN：`python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py up`
- 打开 Hillstone 并确保某个 target 可达：`python3 scripts/autosimlab-net ensure <target>`
- 查看状态：`python3 scripts/autosimlab-net doctor`
- 只关闭 Hillstone：`python3 scripts/autosimlab-net down hillstone`
- 快速强制关闭 Hillstone：`python3 scripts/autosimlab-net down hillstone --force`
- 停止整个 AutoSimLab 会话：`./Stop AutoSimLab.command`

如果需要一个固定入口，优先使用仓库自带的辅助脚本：

- `python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py up`
- `python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py up --target <target>`
- `python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py down`
- `python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py doctor`
- `python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py stop-all`

# 必须遵守的规则

1. `down hillstone` 只停止 compose 容器

- 不删除 Docker image
- 不 teardown compose project
- 不应该顺手改动 compose 配置

2. 不要把“只关 Hillstone”和“全停 AutoSimLab”混为一谈

- 只断开 VPN：用 `autosimlab-net down hillstone`
- 要把 dashboard / worker / launcher 也一起停掉：才用 `Stop AutoSimLab.command`

3. 用户没给 target 时，默认不要追问

- 如果用户只是说“开启 / 连接 Hillstone”，直接拉起共享的 `hillstone` VPN
- 不要因为多个 target 共用同一个 `hillstone` VPN 而追问
- 只有在用户明确要“确保某个集群可达”或点名某个 target 时，才使用 `ensure <target>`
- 如果确实要 target 但用户没给，再简短追问 target 名称

4. 优先执行，不要只报命令

- 用户是在让你开/关 Hillstone 时，直接运行命令
- 只有在用户明确说“只告诉我命令”时，才只给说明不执行

5. 失败时优先给可操作结论

- 如果 Docker Desktop 没启动，明确告诉用户先启动 Docker Desktop
- 如果是 target 名不明确，直接指出缺哪个 target
- 如果是 SSH alias 没有配置 socks5 `ProxyCommand`，直接指出别名还没有走本地 `127.0.0.1:1081`
- 如果是整套 Stop 和单独 down 的语义冲突，先说明差别再执行

# 推荐流程

1. 先判断用户要的是“只关 Hillstone”还是“全停 AutoSimLab”
2. 用户只说“开启”时，直接运行 `python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py up`
3. 用户明确说某个 target，或要求校验某个集群可达时，再运行 `ensure <target>`
4. 关闭 Hillstone 时，默认运行 `down hillstone`
5. 用户明确要求整套停止时，再运行 `Stop AutoSimLab.command`
6. 回复里要说明实际做了什么，以及 Docker image 没有被删除
