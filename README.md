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
config/net/
  profiles.yaml
  targets.yaml
  monitoring.yaml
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

先根据本地环境修改：

- `config/net/profiles.yaml`
- `config/net/targets.yaml`
- `config/net/monitoring.yaml`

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
python3 scripts/autosimlab-net ensure zstu_grjin
```

### 3. 查看资源与打开看板

```bash
python3 scripts/autosimlab resources zstu_grjin
python3 scripts/autosimlab resources gengzi --json
python3 scripts/autosimlab dashboard --open
```

如果你更希望用“打开网页，用完就停”的会话模式：

```bash
python3 scripts/autosimlab dashboard-session --open
```

也可以直接双击仓库根目录里的 `launch_dashboard.command`。

### 4. 准备提交与 automation run

```bash
python3 scripts/autosimlab prepare-submit gengzi --open
python3 scripts/autosimlab run create --software cp2k --target zstu_grjin --input-dir ./cp2k-case
python3 scripts/autosimlab run list
python3 scripts/autosimlab run show <run_id>
python3 scripts/autosimlab worker --once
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
