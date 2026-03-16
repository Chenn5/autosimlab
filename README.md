# netbroker

`netbroker` 是一套给 macOS 用的 HPC 集群访问与调度辅助工具。
它保留了 `Clash Verge + TUN` 常驻前提下的 VPN 编排能力，但项目目标现在只围绕 HPC 工作流：

- 请求登录 / 提交作业时，自动连上对应 VPN
- 配合 Clash Verge，只把目标 hostname 对应的最小必要流量交给该 VPN
- 其他流量继续走 Clash 原有规则
- 提交、登录、同步前自动确保对应 VPN 已连通
- 查询 PBS / Slurm 的队列与节点资源
- 区分 CPU-only、GPU-capable、CPU+GPU 节点
- 查看哪些节点空闲、哪些分区/队列正在排队
- 当目标资源都忙时，给出一个可解释的排队队列建议

## 目录

```text
config/net/
  profiles.yaml   # Clash / EasyConnect / Hillstone profiles
  targets.yaml    # HPC 目标、VPN 绑定、调度器类型
scripts/
  netctl
  hpcctl
src/netbroker/
  ...
tests/
```

## 快速开始

1. 在 [`config/net/profiles.yaml`](config/net/profiles.yaml) 中填入真实 VPN 应用路径。
2. 在 [`config/net/targets.yaml`](config/net/targets.yaml) 中为每个集群填好：
   - `vpn_profile`
   - `scheduler` (`pbs` 或 `slurm`)
   - `submit_root`（网页提交时在远端创建任务目录的根路径）
   - `ssh_alias`
   - `submit_command` (`qsub` 或 `sbatch`)
   - `task_profiles`（可选；按任务类型定义 `any` / `cpu_fullnode_flexible` / `gpu_fullnode` / `hybrid_fullnode`）
3. 确保这些 alias 能通过 `ssh -G <alias>` 解析出正确的 `hostname/user/port`。
4. 运行巡检：

```bash
python3 scripts/netctl doctor
```

5. 同步 Clash 受管直连规则并热重载：

```bash
python3 scripts/netctl sync-rules
```

6. 查询集群资源：

```bash
python3 scripts/hpcctl resources zstu_grjin
python3 scripts/hpcctl resources gengzi --json
```

7. 打开本地网页看板：

```bash
python3 scripts/hpcctl dashboard --open
```

默认地址是 `http://127.0.0.1:8787`。
如果你想要“打开网页后用完即停”的会话模式，也可以直接运行：

```bash
python3 scripts/hpcctl dashboard-session --open
```

这个命令会：

- 启动一个 dashboard 会话
- 自动打开浏览器
- 当页面关闭后一小会儿自动停止服务

如果你更想“点击一下就开”，也可以直接双击仓库根目录里的 `launch_dashboard.command`。
原来的 `python3 scripts/hpcctl dashboard --open` 前台启动方式会继续保留。

这个看板会展示：

- 有哪些队列 / 分区
- 有哪些节点
- 哪些是 CPU 节点、GPU 节点、CPU+GPU 节点
- 哪些节点空闲、哪些处于 mixed 状态
- 现在最适合投到哪个队列
- 如果都满了，应该排到哪个队列

同时它还会暴露一层“submission prep”上下文，给后续自动提交作业直接复用。

网页看板现在还支持第一版“点击提交”：

- 在页面里选择本地任务目录
- 选择任务画像（task profile）
- 自动带出该任务画像当前推荐的队列，但允许你手动改
- 上传到 target 对应的 `submit_root`
- 在远端创建时间戳任务目录
- 直接调用 `qsub` / `sbatch`
- 返回 `job id`、队列和远端目录

网页看板现在还支持第二条“模板生成提交”流程：

- 选择 target 后，自动显示当前支持的软件模板
- 目前支持：
  - `zstu_grjin`: `CP2K`、`VASP`
  - `zstu_zqjiang`: `CP2K`
- `gengzi` 目前只有现成脚本上传模式，没有模板生成模式
- 你只需要上传输入目录、选软件、确认队列/PPN/walltime
- 系统会自动生成 `job.pbs` 再上传提交

8. 做一次“提交前预热”测试：

```bash
python3 scripts/hpcctl prepare-submit gengzi --open
```

这个命令会：

- 先对所有 HPC target 执行 `ensure`
- 把所有相关 VPN 先连起来
- 然后打开看板，并自动聚焦到你准备提交的 target

适合现在这种“先看节点和队列，再决定是否真的提交”的测试流程。

9. 访问集群：

```bash
python3 scripts/hpcctl login zstu_grjin
python3 scripts/hpcctl submit zstu_grjin -- qsub job.pbs
python3 scripts/hpcctl submit gengzi -- sbatch job.slurm
python3 scripts/hpcctl sync gengzi ./calc/ ~/calc/
```

## 网页提交目录约定

第一版网页提交只支持“现成任务目录”，不会自动生成脚本。

- PBS target 的目录根部必须有 `job.pbs`
- Slurm target 的目录根部必须有 `job.slurm`
- 其他输入文件按目录原样上传
- 页面里可以为这次提交选择任务画像：
  - `default`: 沿用通用推荐
  - `cp2k` / `vasp` / `lammps`: 当前配置默认按 CPU 整节点任务处理
  - `gpumd` / `deepmd`: 当前配置默认按 GPU 整节点任务处理
- 上传时默认排除：
  - `*.out`
  - `*.err`
  - `slurm-*`
  - `core*`
  - `.DS_Store`
  - `__pycache__/`
  - `.pytest_cache/`

远端目录格式固定为：

```text
<submit_root>/<YYYYMMDD-HHMMSS>-<job_name>/
```

## 模板生成提交流程

如果你不想自己准备 `job.pbs`，可以直接在网页里使用“模板生成提交”。

当前内置模板：

- `zstu_grjin / CP2K`
  - 环境：`/public/home/grjin/cwh/cp2k-2026.1/...`
  - 无快照时兜底 `ppn=64`
- `zstu_zqjiang / CP2K`
  - 环境：`/public/home/zqjiang/cwh/cp2k-2026.1/...`
  - 无快照时兜底 `ppn=64`
- `zstu_grjin / VASP`
  - 环境：`$HOME/intel/oneapi/setvars.sh` + `module load mathlib/hdf5/intel/1.12.0`
  - 可执行文件：`$HOME/cwh/vasp.6.5.1/vasp.6.5.1/bin/vasp_std`
  - 无快照时兜底 `ppn=32`

模板推荐逻辑：

- 模板不再硬编码 `cpu/gpu` 队列偏好，而是绑定任务画像：
  - 当前 `CP2K`、`VASP` 都按 `cpu_fullnode_flexible` 处理
- `recommended_queue` 优先取该任务画像的“现在可投”推荐；没有时再回落
- `ppn` 优先取当前推荐队列里“最大规格节点”的全部核心数，实现默认整节点提交
- 如果当前拿不到调度快照，`ppn` 才回落到模板内置兜底值
- `walltime` 优先取当前队列的默认 / 推荐 walltime；没有时留空

输入目录要求：

- `CP2K`
  - 上传目录里至少要有一个 `.inp`
  - 页面里选择主输入文件
  - 系统会把输出名自动生成为 `<input_stem>.out`
- `VASP`
  - 上传目录里必须有 `INCAR`、`KPOINTS`、`POSCAR`、`POTCAR`

## `hpcctl resources` 会输出什么

- 当前 target 对应的调度器类型
- 所有队列 / 分区的运行中任务数、排队任务数、节点总数、空闲节点数
- `cpu-only` 节点列表
- `gpu-capable` 节点列表
- `cpu+gpu` 节点列表
- `idle` / `mixed` 节点列表
- `any` / `cpu` / `gpu` / `hybrid` 四类任务的推荐排队队列
- `config/net/targets.yaml` 里配置的任务画像推荐结果
- 每个任务画像当前默认整节点 `ppn`

推荐逻辑是：

- 原始资源推荐仍保留 `any` / `cpu` / `gpu` / `hybrid` 四类视角
- 任务画像推荐是新增的一层：
  - `cpu_fullnode_flexible`：当前有整节点可用时，CPU-only 队列和 GPU 队列同等参与排序
  - `cpu_fullnode_flexible`：只有所有候选都需要排队时，GPU 队列才作为 CPU 任务兜底
  - `gpu_fullnode` / `hybrid_fullnode`：按对应资源类型筛队列，再按整节点可用性排序
- 整节点统计只看该队列里“最大规格节点”，避免把小节点误算成可直接提交
- 默认整节点 `ppn` 取推荐队列 `max_node_cpus`

## `hpcctl dashboard` 会输出什么

网页看板会把同一份调度快照拆成五块：

- `Overview`: 当前 target 下有哪些队列、多少节点、多少 idle 节点
- `Node Views`: CPU / CPU-only / GPU / CPU+GPU / idle / mixed / busy 节点列表
- `Queue Decisions`: 现在该投哪里、满了该排哪里
- `Submission Prep`: target、scheduler、submit_command、推荐队列
- `网页提交`: 选择本地目录、任务画像、覆盖 job name / queue、直接提交
- `模板生成提交`: 软件模板绑定任务画像，自动带出推荐队列和默认整节点 `ppn`
- `Queue Details`: 每个队列包含哪些节点、运行和排队任务数、节点忙闲情况

这部分主要是为后续自动提交作业做准备，所以页面展示和 API 载荷现在同时保留：

- 原始资源推荐（`recommended_now` / `fallback_when_full`）
- 任务画像推荐（`task_profiles[*].recommended_now` / `task_profiles[*].fallback_when_full`）

## 当前设计边界

- 现在只保留 EasyConnect 和 Hillstone 这类 GUI VPN backend；`motionpro` / 数据库访问模块已经移除。
- 默认路由策略是“最小必要流量”：
  - 运行时通过 `ssh -G <alias>` 解析 target 的真实 `hostname`
  - 只把这个 login host 以及 VPN portal 等必要域名加入 Clash 受管直连规则
  - 如果某个集群确实需要更大范围的内部网段，再手动填写 `resource_ips` / `resource_domains` / `resource_cidrs`
- `hpcctl resources` 目前支持：
  - PBS: `qstat -Qf -F json` + `pbsnodes -av -F json`
  - Slurm: `sinfo` + `squeue`
- 如果远端 PBS 不支持 JSON，系统会自动退回 `qstat -Qf` + `pbsnodes -a` 的文本解析模式。
- HPC 目标优先依赖 `ssh_alias`，运行时通过 `ssh -G` 解析真实 `hostname/user/port`，不要求在 YAML 里重复维护账号。
- `ensure` 仍然会在访问前做 VPN 连通性检查；如果 alias 解析出固定 IP，会自动加入当前目标的直连规则候选中。
- host-route 补丁仍只对 [`config/net/targets.yaml`](config/net/targets.yaml) 中明确列出的 `resource_ips` 生效。
