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

- 集群访问前的 VPN 就绪检查与连接编排
- PBS / Slurm 快照采集与队列推荐
- 本地 dashboard、任务上传与模板生成提交
- automation run 的状态机、审批、轮询和 worker
- 面向 CP2K task pack 的 spec-driven 提交、监控、续跑和分析骨架
- 针对 **CP2K** 多任务链路的第一版 run monitor / restart / analysis / dashboard 接入

当前尚未完成、但已经作为明确目标的部分包括：

- 更丰富的 postprocessing
- 跨软件 / 跨任务画像的 analysis
- 自动生成结构化科研报告

## 当前已实现能力

### 1. Submit 与集群接入

- 在登录、提交、同步前自动执行 target 级 `ensure`
- 通过 `ssh -G <alias>` 解析真实主机信息
- 支持 GUI VPN backend 与 docker compose-backed VPN backend

### 2. Queued / Running 资源态感知

- 支持 PBS 与 Slurm 的远端快照采集
- 输出队列、节点、idle/mixed/busy 状态
- 对 `any / cpu / gpu / hybrid` 与任务画像给出推荐队列
- 提供 CLI 与 dashboard 两套视图

### 3. Live Monitor

- 当前主打 **CP2K spec-driven monitor**
- 已接入的主线包括：
  - scheduler 状态
  - step / SCF / artifact 进度
  - ETA、温度、SCF 警告、fatal pattern
  - task-spec 驱动的 warning / stall / stop recommendation
- 支持 worker 轮询和 dashboard 中的 live 观察

### 4. Restart / Analysis

- CP2K run 已支持 `exact_resume / warm_restart_only / rerun_only`
- 已支持的后处理 / 分析任务包括：
  - `aimd_nvt_gamma`
  - `aimd_npt_i_gamma`
  - `geo_opt_periodic_gamma_ot`
  - `geo_opt_crystal_kpoints`
  - `geo_opt_slab_xy`
  - `cell_opt_crystal_kpoints`
  - `band_structure_kpath`
  - `pdos_gamma_supercell`
  - `vibrational_analysis_molecule`
- dashboard run detail 已可展示：
  - live monitor
  - restart 元数据
  - summary.json
  - 表格链接
  - PNG 图预览
- dashboard submission 已增加 `CP2K 任务规格` 模式，可直接按 `task_id + render_context` 发起 spec-driven CP2K run

## 目录结构

```text
autosimlab_cp2k_codex_pack/   # in-repo CP2K task contracts, templates, and specs
config/net/                 # sample config only
docs/                       # developer docs
scripts/
  autosimlab
  autosimlab-net
src/
  autosimlab/   # 主实现
  netbroker/    # 兼容导入层
tests/
AutoSimLab Local Testing.command
AutoSimLab Remote Access.command
Stop AutoSimLab.command
AutoSimLab Local Testing.app/
AutoSimLab Remote Access.app/
```

## CP2K 开发文档

当前 CP2K spec-driven 实现的开发者说明见：

- `docs/CP2K_DEVELOPER_GUIDE.md`

CP2K 相关 task pack 已随仓库一并维护在：

- `autosimlab_cp2k_codex_pack/`

这份文档覆盖：

- 任务加载与 schema 校验
- 模板渲染和参数校验
- 提交器与工作目录布局
- 监控状态机
- 续跑机制
- 后处理和图表产物
- 如何新增一个任务模板

## 快速开始

### 1. 配置集群与网络

真实运行配置建议放在：

- `~/Library/Application Support/autosimlab/config/net/profiles.yaml`
- `~/Library/Application Support/autosimlab/config/net/targets.yaml`
- `~/Library/Application Support/autosimlab/config/net/monitoring.yaml`

仓库里的 `config/net/*.yaml` 只保留样例，不建议直接写入真实集群配置。

至少需要确认：

- VPN 应用路径或 compose backend 路径与 portal 域名
- HPC target 的 `scheduler`、`submit_root`、`ssh_alias`
- 目标集群的 `submit_command` / `sync_command`
- 监控规则中的 polling / physics / cost 阈值

并确保这些 SSH alias 可正常解析：

```bash
ssh -G <alias>
```

### 2. 网络巡检与连接准备

```bash
python3 scripts/autosimlab-net doctor
python3 scripts/autosimlab-net ensure <target>
```

如果 `easyconnect` 或 `hillstone` 配成 docker compose backend，`ensure` 会负责执行 `docker compose up -d`。

对于 `easyconnect`，推荐配一个 `login_command`，例如 `~/easyconnect-docker/easyconnect-vnc.command`，直接打开容器里的 EasyConnect 客户端 VNC 窗口进行登录。关闭 VNC 窗口不会停止后端；需要结束 VPN backend 时，显式执行：

```bash
python3 scripts/autosimlab-net down easyconnect
```

这里的 `down` 对 compose-backed EasyConnect 会执行“停容器”语义，不会删除 Docker image，也不会拆掉 compose 工程；下次 `ensure` 仍可直接复用。

对于 `hillstone`，仓库 sample profile 现在按 Docker 镜像 `caobei2013/docker-hillstone-scvpn-client:latest` 的 `scvpn` compose 服务来约定，默认通过本地 `127.0.0.1:1081` 的 socks5 代理做 target 可达性探测。这里特意让它避开常见的 EasyConnect `1080`。推荐把 compose 工程放在 `~/hillstone-docker`，并至少保留：

- `compose.yaml`
- `.env`

一个最小 `compose.yaml` 可以写成：

```yaml
services:
  scvpn:
    image: caobei2013/docker-hillstone-scvpn-client:latest
    container_name: scvpn
    privileged: true
    restart: always
    cap_add:
      - NET_ADMIN
    devices:
      - /dev/net/tun:/dev/net/tun
    ports:
      - "127.0.0.1:1081:1080"
    env_file:
      - .env
```

对应的 `.env` 至少需要：

```bash
VPN_SERVER=your-vpn-host-or-ip
VPN_PORT=443
VPN_USER=your-username
VPN_PASS=your-password
```

如果 target 走的是这个 socks5-backed Hillstone profile，请把对应的 `ssh_alias` 配成通过本地 socks5 出站，例如：

```sshconfig
Host cluster-slurm-gpu
  HostName login.cluster.example.org
  User your-user
  ProxyCommand /usr/bin/nc -x 127.0.0.1:1081 -X 5 %h %p
```

显式关闭 Hillstone compose backend 时，用：

```bash
python3 scripts/autosimlab-net down hillstone
```

这一步同样只停止容器，不会删除 Docker image 或 compose 配置。

如果你想把 EasyConnect 的开关动作单独交给 Codex 处理，仓库里提供了独立 skill：

- `skills/autosimlab-easyconnect/SKILL.md`

它把“只关闭 EasyConnect”和“运行 `Stop AutoSimLab.command` 停整套会话”明确区分开了，并附带了一个固定入口：

```bash
python3 skills/autosimlab-easyconnect/scripts/easyconnect_ctl.py up
python3 skills/autosimlab-easyconnect/scripts/easyconnect_ctl.py up --target <target>
python3 skills/autosimlab-easyconnect/scripts/easyconnect_ctl.py down
python3 skills/autosimlab-easyconnect/scripts/easyconnect_ctl.py doctor
python3 skills/autosimlab-easyconnect/scripts/easyconnect_ctl.py stop-all
```

其中 `up` 默认只负责拉起共享的 `easyconnect` VPN；只有 `up --target <target>` 才会额外做某个集群的 `ensure` 可达性检查。

Hillstone 也提供了对齐的固定入口：

- `skills/autosimlab-hillstone/SKILL.md`

```bash
python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py up
python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py up --target <target>
python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py down
python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py doctor
python3 skills/autosimlab-hillstone/scripts/hillstone_ctl.py stop-all
```

如果你想保留“docker compose 版 Hillstone”和“原生 macOS App 版 Hillstone”两条路，推荐在真实机器配置里同时保留两个 profile：

- `hillstone`：docker compose-backed SCVPN，走本地 `127.0.0.1:1081` socks5
- `hillstone_app`：原生 `Hillstone Secure Connect.app`

然后只通过 target 的 `vpn_profile` 做切换。例如：

```yaml
targets:
  gengzi:
    vpn_profile: hillstone
```

需要回退到原生 App 时，把它改成：

```yaml
targets:
  gengzi:
    vpn_profile: hillstone_app
```

推荐切换步骤：

1. 先停掉当前模式

```bash
python3 scripts/autosimlab-net down hillstone
python3 scripts/autosimlab-net down hillstone_app --force
```

2. 修改真实机器配置：

- `~/Library/Application Support/autosimlab/config/net/targets.yaml`

3. compose 模式就用 `AutoSimLab Local Testing.app` 或 `hillstone_ctl.py up` 重启测试；原生 App 模式就先打开 `Hillstone Secure Connect.app` 再启动 AutoSimLab

这套切换方式的好处是：target 名、SSH alias、提交流程都不用改，只切换 VPN backend。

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

本地使用时，也可以直接双击仓库根目录里的 `AutoSimLab Local Testing.app` 或 `AutoSimLab Local Testing.command`。
这个 launcher 默认会在网页空闲约 10 分钟后关闭 VPN，但保留 dashboard 服务常驻；如果直接关闭 Terminal 窗口，则会在约 5 秒后关闭 VPN。对于 compose-backed VPN backend，这一步会停止容器，但不会删除 Docker image。可通过 `AUTOSIMLAB_DASHBOARD_IDLE_TIMEOUT=<秒数>` 和 `AUTOSIMLAB_TERMINAL_EXIT_VPN_DELAY=<秒数>` 调整。

远程访问时，可以双击 `AutoSimLab Remote Access.app` 或 `AutoSimLab Remote Access.command`。
它会绑定到 Tailscale 地址，并同时提供桌面版 `/` 和移动版 `/mobile` 页面；空闲约 10 分钟后会关闭 VPN，但保留服务常驻。如果直接关闭 Terminal 窗口，则会在约 5 秒后关闭 VPN。对于 compose-backed VPN backend，这一步会停止容器，但不会删除 Docker image。可通过 `AUTOSIMLAB_MOBILE_IDLE_TIMEOUT=<秒数>` 和 `AUTOSIMLAB_TERMINAL_EXIT_VPN_DELAY=<秒数>` 调整。
如果要把 `.app` 拖到“应用程序”，建议先在该机器上运行一次 `./deploy_mac.command`，它会把当前 checkout 路径写入 launcher app；如果之后仓库路径变了，重新跑一次 deploy 再重新拖拽即可。

如果你想把当前 checkout 启动的 dashboard / worker / launcher 一次性全部停掉，可以直接双击 `Stop AutoSimLab.command`。

这个停止脚本会只针对当前仓库 checkout 查找进程，并顺手执行一次 `python3 scripts/autosimlab-net down`。如果 VPN 走 docker compose backend，这里只会停止容器，不会删除 Docker image。

### 4. 准备提交与 automation run

```bash
python3 scripts/autosimlab prepare-submit <target> --open
python3 scripts/autosimlab run create --software cp2k --target <target> --input-dir ./cp2k-case
python3 scripts/autosimlab run list
python3 scripts/autosimlab run show <run_id>
python3 scripts/autosimlab worker --once
```

## Mac 部署与同步

### 0. GitHub SSH 授权

如果这台 Mac 还没有完成 GitHub 授权，先执行：

```bash
mkdir -p ~/.ssh
chmod 700 ~/.ssh
ssh-keygen -t ed25519 -C "your-github-email@example.com" -f ~/.ssh/id_ed25519
eval "$(ssh-agent -s)"
ssh-add ~/.ssh/id_ed25519
pbcopy < ~/.ssh/id_ed25519.pub
```

然后到 GitHub：

- `Settings -> SSH and GPG keys -> New SSH key`
- 粘贴刚才复制的公钥

接着测试：

```bash
ssh -T git@github.com
```

如果仓库远程地址还不是 SSH，可以切换成：

```bash
git remote set-url origin git@github.com:<your-user>/<your-repo>.git
```

确认成功后，这台 Mac 就可以正常 `clone / pull / push`。

下面这组脚本默认假设你已经手动完成了这些前置条件：

- GUI VPN 软件已安装并能正常登录，或者 compose-backed VPN 工程已恢复并可启动
- `~/.ssh` 已迁移并能登录目标 HPC
- GitHub 授权已完成，仓库可正常 `clone / pull / push`

真实运行配置放在：

- `~/Library/Application Support/autosimlab/config/net/profiles.yaml`
- `~/Library/Application Support/autosimlab/config/net/targets.yaml`
- `~/Library/Application Support/autosimlab/config/net/monitoring.yaml`

当前 checkout 创建的本地 run 工作区默认也放在：

- `~/Library/Application Support/autosimlab/runs/<run_id>/...`
- `~/Library/Application Support/autosimlab/imported_runs/<run_id>/...`

仓库里的 `config/net/*.yaml` 只保留样例，不建议直接写真实集群配置。

### 1. 旧 Mac 导出本机配置

```bash
./export_app_support_config.command
```

这会导出当前机器 `~/Library/Application Support/autosimlab/config/net` 下的三份 YAML，生成一个可迁移的压缩包。

### 2. 新 Mac 首次部署

先 clone 仓库，然后执行：

```bash
./deploy_mac.command \
  --config-archive ~/Desktop/autosimlab-config-my-mac-20260317-120000.tar.gz \
  --install-worker \
  --run-doctor
```

这个脚本会：

- 检查并安装 `Python 3.12`
- 创建或复用仓库内 `.venv`
- 执行 `pip install -e .`
- 把导出的本机配置导入到 `~/Library/Application Support/autosimlab/config/net`
- 确保 `~/Library/Application Support/autosimlab/runs` 与 `imported_runs` 这些稳定工作目录存在
- 可选安装 `launchd` worker
- 可选运行 `autosimlab-net doctor`

### 3. 日常一键更新

```bash
./update_mac.command
```

如果你还想顺手跑一遍网络检查并重启后台 worker：

```bash
./update_mac.command --run-doctor --restart-worker
```

如果你想把另一台 Mac 上最新导出的配置一起同步过来：

```bash
./update_mac.command \
  --config-archive ~/Desktop/autosimlab-config-my-mac-20260317-120000.tar.gz \
  --run-doctor
```

### 4. Docker VPN backend 迁移 checklist

如果 `easyconnect` 或 `hillstone` 走的是 `docker compose` backend，那么迁移时要区分“导入 AutoSimLab 本机配置”和“重建 Docker / VPN 容器运行环境”这两件事。

先说结论：

- 新 Mac 需要先安装并启动一次 Docker Desktop，确保 `docker compose` 可用
- `export_app_support_config.command` / `deploy_mac.command` / `update_mac.command` 这三条链路仍然可继续使用
- 但导出包只包含 `~/Library/Application Support/autosimlab/config/net` 下的三份 YAML，不会自动带上 Docker Desktop、本地镜像/容器、`~/easyconnect-docker` / `~/hillstone-docker` 目录、Keychain 凭据，也不会带上 `runs.sqlite3` 或本地 run 工作区

建议按下面顺序迁移。

旧 Mac：

- 执行 `./export_app_support_config.command`
- 迁移 `~/.ssh`
- 迁移 compose 工程目录；默认示例路径是 `~/easyconnect-docker` 或 `~/hillstone-docker`
- 确认 compose 目录里至少还在：
  - `compose.yaml`
  - `.env`
  - `easyconnect-vnc.command`（仅 EasyConnect 需要）
- 如果你的 compose 目录不在示例路径，记下旧路径

新 Mac 前置：

- 安装 Docker Desktop
- 至少启动一次 Docker Desktop
- clone 本仓库到准备长期保留的位置
- 恢复 `~/.ssh`
- 恢复 compose 工程目录；最省心的做法是仍然放在示例路径
- 把旧 Mac 导出的 `autosimlab-config-...tar.gz` 拷到新 Mac

新 Mac 首次部署：

```bash
./deploy_mac.command \
  --config-archive ~/Desktop/autosimlab-config-my-mac-20260317-120000.tar.gz \
  --install-worker \
  --run-doctor
```

如果新 Mac 上的 compose 路径和旧机不一样，部署后请检查并更新：

- `~/Library/Application Support/autosimlab/config/net/profiles.yaml`

尤其确认这些字段仍然指向正确位置：

- `docker_bin`
- `compose_project_dir`
- `compose_file`
- `compose_env_file`
- `compose_service`
- `connect.login_command`（EasyConnect）
- `connect.socks_proxy_host` / `connect.socks_proxy_port`（Hillstone）

首次验证：

```bash
python3 scripts/autosimlab-net doctor
python3 scripts/autosimlab-net ensure <target>
```

如果需要显式关闭 compose backend：

```bash
python3 scripts/autosimlab-net down easyconnect
python3 scripts/autosimlab-net down hillstone
```

这一步同样只停止容器，不会删除 Docker image 或 compose 配置。

迁移完成后，后续维护方式不变：

- 旧 Mac 导出配置：`./export_app_support_config.command`
- 新 Mac 首次部署：`./deploy_mac.command --config-archive ... --install-worker --run-doctor`
- 日常更新：`./update_mac.command`
- 更新时顺手同步最新配置：`./update_mac.command --config-archive ... --run-doctor`

## 当前 live monitor 开发重点

当前仓库不是在追求“把所有功能都铺满”，而是在优先做对 live monitor 最关键的事情：

- 不同计算任务的运行中状态抽象
- 从 scheduler、stdout、结构化输出中提取可解释信号
- 给出下一步 recommendation，而不只是显示日志
- 为后续 postprocessing / analysis / report 预留稳定的 run 数据结构

就当前代码状态而言，`CP2K` 已经从单一 AIMD 样板扩展到了 task-pack 驱动的多任务链路；后续更适合按“继续复用 run 框架，扩展 parser / task spec / analysis family”的方向演进。

## 当前设计边界

- 现在仍以 macOS 本地控制端为前提
- 网络接入层当前围绕 GUI VPN 与 docker compose-backed VPN backend 工作
- 调度器快照当前支持 PBS / Slurm
- 远端提交仍以脚本上传和模板生成提交为主
- `submit -> queued/running -> live monitor` 已经有可用基础
- `postprocessing -> analysis -> writing report` 目前是明确 roadmap，而不是已完成能力

## 近期 roadmap

- 把 CP2K spec 提交从“自由粘贴 render_context”升级成更友好的参数表单
- 继续提高 CP2K parser 对真实输出版本差异的兼容性
- 扩展更多 live monitor adapter，覆盖更多 DFT / AIMD / ML-MD / ML 软件
- 让 run 数据从“监控”自然衔接到 postprocessing
- 在 analysis 层形成可复用的科研诊断摘要
- 生成结构化、可审阅、可继续人工编辑的报告
