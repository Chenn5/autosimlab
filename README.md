# AutoSimLab

`AutoSimLab` 是一个面向 **DFT / AIMD / ML-MD / ML** 计算模拟任务的全链路自动科研系统。

系统目标链路是：

```text
submit -> queued/running -> live monitor -> postprocessing -> analysis -> writing report
```

当前阶段的工作重点很明确：**持续打磨不同计算任务的 live monitor 能力**。

## 愿景与当前阶段

`AutoSimLab` 的长期目标，不只是“把作业投上去”，而是把计算模拟工作真正串成一条可自动化、可监控、可复盘、可写报告的科研流水线。

当前仓库已经具备这条链路的前半段基础设施：

- 集群访问前的 VPN / Clash 最小必要流量编排
- PBS / Slurm 快照采集与队列推荐
- 本地 dashboard、任务上传与模板生成提交
- automation run 的状态机、审批、轮询和 worker
- 针对 **CP2K AIMD** 的第一版 live monitor

当前尚未完成、但已经作为明确目标的部分包括：

- 更丰富的 postprocessing
- 跨软件 / 跨任务画像的 analysis
- 自动生成结构化科研报告

## 当前已实现能力

### 1. Submit 与集群接入

- 在登录、提交、同步前自动执行 target 级 `ensure`
- 通过 `ssh -G <alias>` 解析真实主机信息
- 结合 Clash 管理 DIRECT 规则，只放行最小必要的目标流量
- 支持 GUI VPN backend（当前主要是 EasyConnect / Hillstone）

### 2. Queued / Running 资源态感知

- 支持 PBS 与 Slurm 的远端快照采集
- 输出队列、节点、idle/mixed/busy 状态
- 对 `any / cpu / gpu / hybrid` 与任务画像给出推荐队列
- 提供 CLI 与 dashboard 两套视图

### 3. Live Monitor

- 当前主打 **CP2K AIMD**
- 跟踪 scheduler 状态、step 进度、ETA、温度、SCF 警告、fatal pattern
- 支持 worker 轮询和 dashboard 中的 live 观察
- 已经形成后续扩展到更多软件和任务类型的基础结构

## 目录结构

```text
config/net/                 # sample config only
scripts/
  autosimlab
  autosimlab-net
src/
  autosimlab/   # 主实现
  netbroker/    # 兼容导入层
tests/
launch_dashboard.command
```

## 快速开始

### 1. 配置集群与网络

真实运行配置建议放在：

- `~/Library/Application Support/autosimlab/config/net/profiles.yaml`
- `~/Library/Application Support/autosimlab/config/net/targets.yaml`
- `~/Library/Application Support/autosimlab/config/net/monitoring.yaml`

仓库里的 `config/net/*.yaml` 只保留样例，不建议直接写入真实集群配置。

至少需要确认：

- VPN 应用路径与 portal 域名
- HPC target 的 `scheduler`、`submit_root`、`ssh_alias`
- 目标集群的 `submit_command` / `sync_command`
- 监控规则中的 polling / physics / cost 阈值

并确保这些 SSH alias 可正常解析：

```bash
ssh -G <alias>
```

### 2. 网络巡检与规则同步

```bash
python3 scripts/autosimlab-net doctor
python3 scripts/autosimlab-net sync-rules
python3 scripts/autosimlab-net ensure <target>
```

### 3. 查看资源与打开看板

```bash
python3 scripts/autosimlab resources <target>
python3 scripts/autosimlab resources <target> --json
python3 scripts/autosimlab dashboard --open
```

如果你更希望用“打开网页，用完就停”的会话模式：

```bash
python3 scripts/autosimlab dashboard-session --open
```

也可以直接双击仓库根目录里的 `launch_dashboard.command`。

### 4. 准备提交与 automation run

```bash
python3 scripts/autosimlab prepare-submit <target> --open
python3 scripts/autosimlab run create --software cp2k --target <target> --input-dir ./cp2k-case
python3 scripts/autosimlab run list
python3 scripts/autosimlab run show <run_id>
python3 scripts/autosimlab worker --once
```

## 新 Mac 一键部署

如果你已经把仓库 clone 到新 Mac，可以直接在仓库根目录运行：

```bash
./bootstrap_mac.command
```

这个脚本会：

- 自动选择或安装 `Python 3.12`
- 创建仓库内的 `.venv`
- 执行 `pip install -e .`
- 可选导入旧机器上的 `config/net/*.yaml` 到 `~/Library/Application Support/autosimlab/config/net`
- 可选导入旧机器上的 `~/.ssh` 与 `~/Library/Application Support/autosimlab`
- 可选安装 `launchd` worker

如果你想从旧 Mac 先打一个迁移包，在旧机器上运行：

```bash
./export_mac_bundle.command
```

它会默认导出：

- 当前生效的 `config/net/*.yaml`
- `~/.ssh`
- `~/Library/Application Support/autosimlab`

然后把生成的 `tar.gz` 拷到新 Mac，在新机器上直接导入：

```bash
./bootstrap_mac.command \
  --bundle ~/Desktop/autosimlab-migration-my-mac-20260317-103000.tar.gz \
  --install-worker \
  --run-doctor
```

如果旧 Mac 已开启 SSH，可以直接从新 Mac 拉取旧配置：

```bash
./bootstrap_mac.command \
  --source-repo youruser@old-mac.local:/Users/youruser/autosimlab \
  --source-home youruser@old-mac.local:/Users/youruser \
  --install-worker \
  --run-doctor \
  --yes
```

如果你只想先把环境装起来，也可以不传任何参数，后续再手动调整：

- `~/Library/Application Support/autosimlab/config/net/profiles.yaml`
- `~/Library/Application Support/autosimlab/config/net/targets.yaml`
- `~/Library/Application Support/autosimlab/config/net/monitoring.yaml`
- `~/.ssh/config`

## 日常一键更新

当 GUI 软件和 `~/.ssh` 已经在这台 Mac 上稳定可用后，平时更新仓库可以直接运行：

```bash
./update_mac.command
```

如果你还想顺手跑一遍网络检查并重启后台 worker：

```bash
./update_mac.command --run-doctor --restart-worker
```

如果你想把另一台 Mac 上最新的本机配置也同步过来，可以配合 bundle：

```bash
./update_mac.command \
  --bundle ~/Desktop/autosimlab-migration-my-mac-20260317-103000.tar.gz \
  --run-doctor
```

## 当前 live monitor 开发重点

当前仓库不是在追求“把所有功能都铺满”，而是在优先做对 live monitor 最关键的事情：

- 不同计算任务的运行中状态抽象
- 从 scheduler、stdout、结构化输出中提取可解释信号
- 给出下一步 recommendation，而不只是显示日志
- 为后续 postprocessing / analysis / report 预留稳定的 run 数据结构

就当前代码状态而言，`CP2K AIMD` 是 live monitor 的主样板，后续更适合按“复用 run 框架，扩展 workflow adapter”的方向继续演进。

## 当前设计边界

- 现在仍以 macOS 本地控制端为前提
- 网络接入层仍然围绕 GUI VPN + Clash 协同
- 调度器快照当前支持 PBS / Slurm
- 远端提交仍以脚本上传和模板生成提交为主
- `submit -> queued/running -> live monitor` 已经有可用基础
- `postprocessing -> analysis -> writing report` 目前是明确 roadmap，而不是已完成能力

## 近期 roadmap

- 扩展更多 live monitor adapter，覆盖更多 DFT / AIMD / ML-MD / ML 软件
- 让 run 数据从“监控”自然衔接到 postprocessing
- 在 analysis 层形成可复用的科研诊断摘要
- 生成结构化、可审阅、可继续人工编辑的报告
