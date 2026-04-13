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
- 该 CP2K submission 预览现在也支持 builder-first 选择：按 `recipe + system_profile + task_blueprint + patch_ids` 组装任务，并在提交前返回 resolved `task_id`、参数来源、workflow plan 与 output bundle 提示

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
AutoSimLab Container.command
AutoSimLab Container Remote Access.command
AutoSimLab Container Rebuild.command
AutoSimLab Remote Access.command
Stop AutoSimLab Container.command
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

### 本地开发与容器部署的分工

推荐把两条路径明确分开：

- 本地开发
  - 继续使用仓库里的原版开发方式
  - 例如 `.venv`、`python3 scripts/autosimlab ...`、本机 `~/Library/Application Support/autosimlab/...`
- 容器部署
  - 用来做复现、更新、迁移到其他电脑、以及减少宿主机依赖
  - 读取单独生成的容器专用 config / SSH config / router config
  - 默认 dashboard 端口与本地版错开，避免互相抢占

也就是说，容器入口不会替换你当前的本地开发依赖；它只是并行增加一条“方便部署”的运行方式。

### 1. 配置集群与网络

真实运行配置建议放在：

- `~/Library/Application Support/autosimlab/config/net/profiles.yaml`
- `~/Library/Application Support/autosimlab/config/net/targets.yaml`
- `~/Library/Application Support/autosimlab/config/net/monitoring.yaml`

如果你在容器里运行 core 服务，可以用环境变量把本地数据根改到别处，例如：

```bash
AUTOSIMLAB_DATA_ROOT=/var/lib/autosimlab
```

这时配置会优先从 `/var/lib/autosimlab/config/net/` 读取，run 数据会写到 `/var/lib/autosimlab/` 下。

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

对于 `easyconnect`，现在更推荐用 CLI image `hagb/docker-easyconnect:cli`，把连接参数放在 `.env` 里，由容器自己完成登录并对宿主机暴露 socks5 代理。项目里的示例现在默认把端口绑定到所有网卡，方便另一台设备通过服务机 IP（更推荐 WireGuard IP）复用这个代理；如果你只想本机使用，也可以把 bind host 改回 `127.0.0.1`。推荐把 compose 工程放在 `~/easyconnect-docker`，并至少保留：

- `compose.yaml`
- `.env`
- `~/.easyconn` 或你在 `.env` 里配置的 `EC_STATE_FILE`

一个最小 `compose.yaml` 可以写成：

```yaml
services:
  easyconnect:
    image: hagb/docker-easyconnect:cli
    platform: linux/amd64
    container_name: easyconnect
    restart: unless-stopped
    cap_add:
      - NET_ADMIN
    devices:
      - /dev/net/tun:/dev/net/tun
    environment:
      EC_VER: ${EC_VER}
      CLI_OPTS: -d ${EC_SERVER} -u ${EC_USER} -p ${EC_PASS}
    volumes:
      - ${EC_STATE_FILE}:/root/.easyconn
    ports:
      - "${EC_SOCKS_BIND_HOST:-0.0.0.0}:${EC_SOCKS_PORT}:1080"
      - "${EC_HTTP_BIND_HOST:-0.0.0.0}:${EC_HTTP_PORT}:8888"
```

对应的 `.env` 至少需要：

```bash
EC_VER=7.6.3
EC_SERVER=vpn.example.edu
EC_USER=your-username
EC_PASS=your-password
EC_STATE_FILE=~/.easyconn
EC_SOCKS_BIND_HOST=0.0.0.0
EC_HTTP_BIND_HOST=0.0.0.0
EC_SOCKS_PORT=1080
EC_HTTP_PORT=8888
```

如果 AutoSimLab 和 `ssh` 都跑在这台服务机本机上，仍然建议让对应的 `ssh_alias` 继续通过本地 socks5 出站，例如：

```sshconfig
Host cluster-pbs-a
  HostName login.cluster.example.org
  User your-user
  ProxyCommand /usr/bin/nc -x 127.0.0.1:1080 -X 5 %h %p
```

如果你的 EasyConnect portal 必须经过网页登录、VNC 界面确认、验证码/扫码等人工交互，CLI 版可能不适用。这种情况下建议保留单独的 GUI/VNC compose 工程和 profile，按需切回原来的登录方式。

显式关闭 EasyConnect compose backend 时，用：

```bash
python3 scripts/autosimlab-net down easyconnect
```

这里的 `down` 对 compose-backed EasyConnect 会执行“停容器”语义，不会删除 Docker image，也不会拆掉 compose 工程；下次 `ensure` 仍可直接复用。

对于 `hillstone`，仓库 sample profile 现在按 Docker 镜像 `caobei2013/docker-hillstone-scvpn-client:latest` 的 `scvpn` compose 服务来约定。项目里的示例默认也会把 socks5 端口绑定到所有网卡，方便另一台设备通过服务机 IP（更推荐 WireGuard IP）复用；这里特意让它避开常见的 EasyConnect `1080`。推荐把 compose 工程放在 `~/hillstone-docker`，并至少保留：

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
      - "${HS_SOCKS_BIND_HOST:-0.0.0.0}:${HS_SOCKS_PORT:-1081}:1080"
    env_file:
      - .env
```

对应的 `.env` 至少需要：

```bash
VPN_SERVER=your-vpn-host-or-ip
VPN_PORT=443
VPN_USER=your-username
VPN_PASS=your-password
HS_SOCKS_BIND_HOST=0.0.0.0
HS_SOCKS_PORT=1081
```

如果 AutoSimLab 和 `ssh` 都跑在这台服务机本机上，请让对应的 `ssh_alias` 继续通过本地 socks5 出站，例如：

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

对于不想让 AutoSimLab 自己管理 VPN 生命周期、而是让核心服务只“消费一个已经存在的代理出口”的场景，现在也支持两类 backend：

- `external_proxy`
  - 直接连接某个外部 SOCKS5 代理出口
  - `ensure` 只做 reachability 检查，不会拉起或关闭该代理服务
- `router_proxy`
  - 连接一个共享的路由代理
  - 目标流量最终走直连 / EasyConnect / Hillstone，由路由代理按规则决定

如果 target 使用的是 `external_proxy` 或 `router_proxy`，CLI 在执行 `ssh` / `rsync` 时会自动附带 SOCKS5 `ProxyCommand`，所以不再要求宿主机本地 `127.0.0.1:108x` 代理约定。

如果是另一台设备复用这台服务机上的 EasyConnect / Hillstone socks5，客户端不要填 `127.0.0.1`，而要填服务机对该客户端可达的地址；优先推荐服务机的 WireGuard IP，其次再考虑局域网 IPv4。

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

## Docker 部署骨架

仓库现在提供了第一版容器化骨架：

- [Dockerfile](Dockerfile)
- [compose.yaml](compose.yaml)
- [docker/router/sing-box.json](docker/router/sing-box.json)
- [scripts/autosimlab-container](scripts/autosimlab-container)
- [AutoSimLab Container.command](AutoSimLab%20Container.command)
- [AutoSimLab Container Rebuild.command](AutoSimLab%20Container%20Rebuild.command)
- [Stop AutoSimLab Container.command](Stop%20AutoSimLab%20Container.command)

默认思路是：

- `autosimlab-core`
  - 跑 dashboard / CLI
- `autosimlab-worker`
  - 跑轮询 worker
- `autosimlab-router`
  - 可选
  - 只暴露给 Docker 内部网络的 SOCKS5 路由代理
- `easyconnect` / `hillstone`
  - 继续用你已有镜像和登录方式
  - 建议也加入共享 Docker network `autosimlab_mesh`

一个最小启动方式可以是：

```bash
docker compose up -d autosimlab-core autosimlab-worker
```

如果你还想把 router 一起启动：

```bash
docker compose --profile router up -d
```

这套骨架默认把容器内数据根固定在 `/var/lib/autosimlab`，但宿主机会把 `~/Library/Application Support/autosimlab` bind mount 到这个目录。这样 `runs.sqlite3`、`runs/`、`imported_runs/`、以及 `raw_results/` 仍然落在宿主机常规位置，容器只是直接使用这份宿主机数据。容器内 `ssh` / `rsync` 会在 `external_proxy` / `router_proxy` profile 下自动附带 SOCKS5 `ProxyCommand`。也就是说，只要 Docker 网络里的代理服务名可解析，AutoSimLab core 就不需要依赖宿主机 Shadowrocket。

推荐直接使用这个独立入口，而不是手工记一堆临时命令：

```bash
python3 scripts/autosimlab-container prepare
python3 scripts/autosimlab-container build
python3 scripts/autosimlab-container up
python3 scripts/autosimlab-container ps
python3 scripts/autosimlab-container smoke zstu_grjin zstu_zqjiang gengzi
python3 scripts/autosimlab-container down
```

如果你更希望双击启动，现在也可以直接用：

```text
./AutoSimLab Container.command
./AutoSimLab Container Remote Access.command
./AutoSimLab Container Rebuild.command
./Stop AutoSimLab Container.command
```

这三个 launcher 会优先复用仓库里的 `.venv`；如果没有合适的开发虚拟环境，会自动在仓库根目录创建一个独立的 `.container-venv`，只安装容器部署入口需要的最小 Python 依赖，不影响你原来的开发环境。

推荐用法是：

- 日常启动
  - `./AutoSimLab Container.command`
  - 不重新 build，直接复用已有 `autosimlab-core:local`
- 远程访问启动
  - `./AutoSimLab Container Remote Access.command`
  - 启动 docker 版 dashboard，但不在本机自动打开浏览器，并打印桌面版 `/` 与移动版 `/mobile` 远程访问地址
- 代码或依赖更新后重建
  - `./AutoSimLab Container Rebuild.command`
  - 等价于 `python3 scripts/autosimlab-container build`
  - 只重建 `autosimlab-core`，不启动容器，也不打开网页
  - 重建完成后，再按需运行 `./AutoSimLab Container.command` 或 `./AutoSimLab Container Remote Access.command`

`build` 与 `up --build` 默认都会优先使用已经验证过可构建的 GHCR Python 基底：

```text
ghcr.io/astral-sh/uv:python3.12-trixie-slim
```

如果这台机器临时拉不到 GHCR manifest，构建流程现在会自动回退到兼容的 `python:3.12-slim-bookworm`；如果你想固定使用别的基底，仍然可以显式传 `--base-image`。

如果构建机访问 GHCR / Debian / Docker Hub 较慢，可以在执行 `Container Rebuild.command` 前显式透传代理：

```bash
HTTP_PROXY=http://127.0.0.1:1082 \
HTTPS_PROXY=http://127.0.0.1:1082 \
ALL_PROXY=socks5://127.0.0.1:1082 \
'./AutoSimLab Container Rebuild.command'
```

这些变量会传进 Docker build，用于 `apt-get` 和镜像下载阶段。

如果你以后想切回别的基础镜像，仍然可以显式覆盖：

```bash
python3 scripts/autosimlab-container build --base-image <your-image>
```

容器 build / up 流程会做几件事：

- 从本机 `~/Library/Application Support/autosimlab/config/net/` 生成容器专用配置
- 自动去掉容器里不兼容的 SSH 选项
- 自动生成 router 规则
- 把 `easyconnect` / `hillstone` 相关 HPC target 切到容器专用的 `router_proxy`
- 保持宿主机原来的 AutoSimLab 配置不变
- `up` 时会在主机侧启动一个 session watcher
  - 容器项目启动时会先自动拉起 `easyconnect` / `hillstone`
  - 网页关闭并空闲约 10 分钟后自动关闭这两个 VPN 容器
  - 再次打开网页、heartbeat 恢复后会再次拉起它们

默认 dashboard 端口是 `8878`，故意与本地开发常用的 `8787` 错开，避免两套入口互相影响。
如果你希望把容器版 dashboard 暴露给远程设备访问，但不想在当前机器自动弹出浏览器，直接用 `./AutoSimLab Container Remote Access.command` 即可。它会沿用同一个 compose 启动流程，只是额外打印本机 `127.0.0.1` 与当前主机局域网 IPv4 的访问 URL，并禁用本地 `open`。可通过 `AUTOSIMLAB_CONTAINER_DASHBOARD_PORT` 改端口，通过 `AUTOSIMLAB_CONTAINER_DISPLAY_HOST` 改打印出来的访问主机名。

### 迁移到另一台电脑的最简步骤

如果目标是“继续在原版本地开发，但容器版负责部署/更新/同步”，现在更推荐直接用加密的 machine bundle：

1. 旧 Mac 运行 `./export_machine_bundle.command`
2. 新 Mac 安装 Docker Desktop，并至少启动一次
3. 新 Mac clone 这个仓库
4. 新 Mac 运行：
   - `./restore_machine_bundle.command --bundle ~/Desktop/autosimlab-machine-....tar.gz.enc`
5. 打开 [http://localhost:8878](http://localhost:8878)

`restore_machine_bundle.command` 会恢复：

- `~/Library/Application Support/autosimlab/config/net`
- `~/easyconnect-docker`
- `~/hillstone-docker`
- `~/.easyconn`
- `~/.ssh`（包含私钥）

并自动执行：

- `./deploy_mac.command --run-doctor`
- 按需重建 `autosimlab-core` 并启动 `./AutoSimLab Container.command`

这条迁移路径不会替换你的本地开发方式；它只是把容器部署相关的 config、router、VPN compose 和 SSH 环境一起恢复出来。

这一版 `compose.yaml` 还做了几项偏操作性的默认设置，主要是为了让宿主机目录分布更直观、迁移更简单：

- run 数据库、`runs/`、`imported_runs/`
  - 默认直接 bind mount 宿主机 `~/Library/Application Support/autosimlab` 到容器 `/var/lib/autosimlab`
  - `raw_results/` 可以继续像普通文件夹一样在宿主机直接打开
  - 不再需要去 Docker named volume 里找运行数据
- 宿主机输入区
  - 单独挂到 `/workspace`
  - 对应仓库里的 `./runtime/workspace`
  - bind mount 使用 `consistency: cached`
  - 更适合“宿主机准备输入文件，容器主要读取”的路径
- 容器临时目录
  - `/tmp` 改成 `tmpfs`
  - 上传、打包、临时文件、短生命周期中间产物会更轻一些
- `.ssh`
  - 继续只读挂载
  - 也单独标成 `cached`

如果你要走大文件输入，建议把输入先放到：

```text
./runtime/workspace/
```

然后在容器内用 `/workspace/...` 访问。这样大文件 staging 走独立路径，而 run 结果继续落在宿主机的 `~/Library/Application Support/autosimlab` 里，便于 Finder 直接查看、备份和迁移。

当前样板 router 规则已经按这两个 target 预置：

- `10.11.101.29/32`
  - 走 `easyconnect`
  - 对应 `ZSTU`
- `192.168.173.1/32`
  - 走 `hillstone`
  - 对应 `gengzi`

如果你习惯的是 Shadowrocket 规则写法，可以把它理解成下面两条在 `sing-box` 里的等价配置：

- `IP-CIDR,10.11.101.29/32,ZSTU,no-resolve`
- `IP-CIDR,192.168.173.1/32,GENGZI,no-resolve`

这里的 `no-resolve` 语义对应到 `sing-box` 里，就是直接按 `ip_cidr` 命中，不额外做域名解析。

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
它默认会绑定到 `0.0.0.0`，并打印本机 `127.0.0.1` 与当前主机局域网 IPv4 的桌面版 `/` 和移动版 `/mobile` 页面地址；空闲约 10 分钟后会关闭 VPN，但保留服务常驻。如果直接关闭 Terminal 窗口，则会在约 5 秒后关闭 VPN。对于 compose-backed VPN backend，这一步会停止容器，但不会删除 Docker image。可通过 `AUTOSIMLAB_MOBILE_IDLE_TIMEOUT=<秒数>` 和 `AUTOSIMLAB_TERMINAL_EXIT_VPN_DELAY=<秒数>` 调整。
如果要把 `.app` 拖到“应用程序”，建议先在该机器上运行一次 `./deploy_mac.command`，它会把当前 checkout 路径写入 launcher app；如果之后仓库路径变了，重新跑一次 deploy 再重新拖拽即可。

如果你想把当前 checkout 启动的 dashboard / worker / launcher 一次性全部停掉，可以直接双击 `Stop AutoSimLab.command`。

这个停止脚本会只针对当前仓库 checkout 查找进程，并顺手执行一次 `python3 scripts/autosimlab-net down`。如果 VPN 走 docker compose backend，这里只会停止容器，不会删除 Docker image。

### MotionPro 测试容器

如果你手里有厂商提供的 Linux MotionPro 安装包，例如：

```text
~/Downloads/MotionPro_Linux_CentOS_x64.sh
```

仓库现在也提供了一套单独的测试容器骨架，方便先验证“这个 MotionPro 客户端能不能在容器里把 VPN 连起来”，而不影响现有的 EasyConnect / Hillstone 路径。

推荐顺序：

```bash
./scripts/motionpro-container build --installer ~/Downloads/MotionPro_Linux_CentOS_x64.sh
./scripts/motionpro-container run --name motionpro-test --detach
./scripts/motionpro-container shell --name motionpro-test
```

进入容器后，可以直接试：

```bash
MotionPro --host <vpn-endpoint>
```

或者：

```bash
vpn_cmdline --host <vpn-endpoint>
```

这套 helper 会：

- 把本地安装包暂存到 `runtime/motionpro-build/`
- 用 `linux/amd64` 构建一个新的 Rocky Linux 8 MotionPro 客户端镜像
- 在容器启动时拉起 `vpnd`
- 用 `--privileged` 启动测试容器，便于后续访问 `/dev/net/tun`

清理测试容器时，用：

```bash
./scripts/motionpro-container rm --name motionpro-test
```

注意：

- 这只是“MotionPro 客户端测试容器”，不是现成的 SOCKS5 节点
- 当前仓库没有把 MotionPro 自动转成 socks5；如果后面确认 VPN 能正常连，再考虑额外叠一层代理服务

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

如果用容器化 core 部署，容器内仍会看到 `/var/lib/autosimlab/`，但宿主机默认会把 `~/Library/Application Support/autosimlab` bind mount 到这个位置；如果你显式设置了 `AUTOSIMLAB_DATA_ROOT`，容器部署也会跟着切换宿主机数据根。

仓库里的 `config/net/*.yaml` 只保留样例，不建议直接写真实集群配置。

### 推荐：完整机器迁移（加密 machine bundle）

#### 最短 SOP（给自己看）

如果目标是“把旧 Mac 的机器侧配置迁到新 Mac，并尽量少折腾”，直接按这版走：

1. 旧 Mac 导出 machine bundle：

```bash
./export_machine_bundle.command
```

2. 如果希望新 Mac 不本地 build `autosimlab-core`，旧 Mac 再额外导出镜像：

```bash
./export_autosimlab_core_image.command
```

3. 新 Mac clone 仓库：

```bash
git clone <your-repo-url>
cd autosimlab
```

4. 新 Mac 恢复：

- 有预构建镜像时，优先用：

```bash
./restore_machine_bundle.command \
  --bundle ~/Desktop/autosimlab-machine-<hostname>-<timestamp>.tar.gz.enc \
  --image-archive ~/Desktop/autosimlab-core-local-<timestamp>.tar.gz
```

- 没有预构建镜像时，用：

```bash
./restore_machine_bundle.command \
  --bundle ~/Desktop/autosimlab-machine-<hostname>-<timestamp>.tar.gz.enc
```

5. 恢复后手动验两条：

```bash
docker exec autosimlab-core sh -lc 'ssh -G gengzi >/dev/null && echo SSH_CONFIG_OK'
docker exec autosimlab-core python3 scripts/autosimlab resources zstu_grjin --json | head
```

记忆点：

- `machine bundle` 负责恢复宿主机侧配置、VPN compose 目录、`.easyconn`、`~/.ssh`
- 带 `--image-archive` 时会 `docker load` 预构建的 `autosimlab-core:local`，然后直接启动容器
- 不带 `--image-archive` 时会优先复用本机已存在的 `autosimlab-core:local`；如果本机没有该镜像，则会走容器 rebuild
- 如果新机访问 `docker.io` / Debian 源不稳定，优先导出并携带 `--image-archive`；否则给 restore 命令本身透传代理环境变量
- 只改宿主机侧 EasyConnect / Hillstone compose 目录时，不需要重新构建 `autosimlab-core` 镜像；重启对应 VPN compose 服务即可
- `runtime/container-ssh/config`、`runtime/container-config/net`、`runtime/container-router/sing-box.json` 都是启动时自动再生成的派生文件，不需要手工迁

如果你想把一台旧 Mac 的“代码外机器状态”整体迁到新 Mac，推荐直接用：

旧 Mac：

```bash
./export_machine_bundle.command
```

这会生成一个加密 bundle，默认类似：

```text
~/Desktop/autosimlab-machine-<hostname>-<timestamp>.tar.gz.enc
```

bundle 默认包含：

- `~/Library/Application Support/autosimlab/config/net`
- `~/easyconnect-docker`
- `~/hillstone-docker`
- `~/.easyconn`
- `~/.ssh`（包含私钥）

如果你修改了 `~/easyconnect-docker` 或 `~/hillstone-docker` 里的 `compose.yaml` / `.env`，并希望另一台机器通过 `restore_machine_bundle.command` 拿到同样的变更，那么需要重新导出 machine bundle；因为这些文件属于机器侧状态，不在 repo 内，也不在 `autosimlab-core` 镜像里。

bundle 默认不包含：

- `runs.sqlite3`
- `~/Library/Application Support/autosimlab/runs/`
- `~/Library/Application Support/autosimlab/imported_runs/`
- Docker images / containers / volumes
- `runtime/container-ssh/config`
- `runtime/container-config/net`
- `runtime/container-router/sing-box.json`

上面这几个 `runtime/` 下的文件属于容器启动时自动生成的派生物，不是源配置；恢复后重新执行容器入口会自动再生成。

新 Mac：

```bash
git clone <your-repo-url>
cd autosimlab
./restore_machine_bundle.command --bundle ~/Desktop/autosimlab-machine-<hostname>-<timestamp>.tar.gz.enc
```

恢复脚本会把文件恢复到固定位置：

- `~/Library/Application Support/autosimlab/config/net`
- `~/easyconnect-docker`
- `~/hillstone-docker`
- `~/.easyconn`
- `~/.ssh`

并自动执行：

- `./deploy_mac.command --run-doctor`
- 按需重建 `autosimlab-core` 并启动 `./AutoSimLab Container.command`

### 推荐：分发预构建 `autosimlab-core`

如果你希望新机恢复时不再本地 build `autosimlab-core`，而是直接导入开发机打好的镜像，可以在开发机上额外导出一份镜像包：

```bash
./export_autosimlab_core_image.command
```

默认会生成类似：

```text
~/Desktop/autosimlab-core-local-<timestamp>.tar.gz
```

新机恢复时可以直接一起带上：

```bash
git clone <your-repo-url>
cd autosimlab
./restore_machine_bundle.command \
  --bundle ~/Desktop/autosimlab-machine-<hostname>-<timestamp>.tar.gz.enc \
  --image-archive ~/Desktop/autosimlab-core-local-<timestamp>.tar.gz
```

这条路径会：

- 恢复 machine bundle 里的宿主机配置和密钥
- `docker load` 导入预构建的 `autosimlab-core:local`
- 启动 `./AutoSimLab Container.command`

这样新机启动容器时就不需要本地 build `autosimlab-core`，也就不需要在新机上额外拉取构建基础镜像来完成本地构建。

如果你这台新机不带 `--image-archive`，恢复流程里会触发和 `./AutoSimLab Container Rebuild.command` 等价的在线 build。此时如果拉 `ghcr.io/astral-sh/uv` 之类基础镜像失败，通常就是新机访问 GHCR / Docker Hub 不通；可以直接把代理变量加在 restore 命令前面，例如：

```bash
HTTP_PROXY=http://127.0.0.1:1082 \
HTTPS_PROXY=http://127.0.0.1:1082 \
ALL_PROXY=socks5://127.0.0.1:1082 \
./restore_machine_bundle.command \
  --bundle ~/Desktop/autosimlab-machine-<hostname>-<timestamp>.tar.gz.enc
```

恢复完成后，推荐再手动验两条：

```bash
docker exec autosimlab-core sh -lc 'ssh -G gengzi >/dev/null && echo SSH_CONFIG_OK'
docker exec autosimlab-core python3 scripts/autosimlab resources zstu_grjin --json | head
```

如果你看到 `SSH_CONFIG_OK`，且第二条开始输出 JSON，说明容器专用 ssh/config 路径已经按预期工作。

### 推荐：只迁移项目主体，不迁移配置（从零手填）

如果你不想迁移旧机器的私钥、VPN compose 目录、`.easyconn` 或任何真实配置，只想把项目主体带到一台新机器，再在新机器上重新手工填配置，建议按下面顺序做。

目标原则：

- repo 里只保留代码和 sample config
- 真实配置全部写在 `~/Library/Application Support/autosimlab/config/net`
- 先只打通一个 target，再继续补其他 target

#### 第 1 步：安装基础依赖

新 Mac 先准备：

- Docker Desktop
- `python3`
- `git`

并至少启动一次 Docker Desktop，确保 `docker compose` 可用。

#### 第 2 步：clone 项目并初始化本地环境

```bash
git clone <your-repo-url>
cd autosimlab
./deploy_mac.command --run-doctor
```

这一步会：

- 创建或复用仓库内 `.venv`
- 安装 Python 依赖
- 创建 `~/Library/Application Support/autosimlab/`
- 创建 `~/Library/Application Support/autosimlab/config/net/`

如果这时还没填真实配置，`doctor` 报 placeholder / reachability 问题是正常的。

#### 第 3 步：把 sample config 复制成真实配置

```bash
mkdir -p ~/Library/Application\ Support/autosimlab/config/net
cp config/net/profiles.yaml ~/Library/Application\ Support/autosimlab/config/net/profiles.yaml
cp config/net/targets.yaml ~/Library/Application\ Support/autosimlab/config/net/targets.yaml
cp config/net/monitoring.yaml ~/Library/Application\ Support/autosimlab/config/net/monitoring.yaml
```

从这一步开始，后续只编辑用户目录里的三份 YAML，不要把真实配置写回仓库里的 sample 文件。

#### 第 4 步：先配置一个 VPN backend

建议先只配置一个最常用的 target 对应的 VPN，再去补第二个。

如果先配 EasyConnect CLI：

1. 建目录：

```bash
mkdir -p ~/easyconnect-docker
cp docker/easyconnect-cli/compose.yaml.example ~/easyconnect-docker/compose.yaml
cp docker/easyconnect-cli/.env.example ~/easyconnect-docker/.env
touch ~/.easyconn
```

2. 编辑 `~/easyconnect-docker/.env`，至少填：

- `EC_SERVER`
- `EC_USER`
- `EC_PASS`
- `EC_STATE_FILE`
- 如果要让别的设备复用这个代理，再确认 `EC_SOCKS_BIND_HOST=0.0.0.0`

3. 编辑 `~/Library/Application Support/autosimlab/config/net/profiles.yaml`，确认 `easyconnect` 指向：

- `compose_project_dir: ~/easyconnect-docker`
- `compose_file: ~/easyconnect-docker/compose.yaml`
- `compose_env_file: ~/easyconnect-docker/.env`
- `connect.socks_proxy_host: 127.0.0.1`
- `connect.socks_proxy_port: 1080`

这里的 `connect.socks_proxy_host` 仍然是 AutoSimLab 本机访问这个代理时使用的地址，不是 compose 对外监听地址。示例 compose 现在默认监听所有网卡；如果远端设备要复用它，请在远端填写服务机的可达 IP，优先推荐 WireGuard IP。

如果先配 Hillstone：

1. 建目录并准备 `.env`

```bash
mkdir -p ~/hillstone-docker
```

2. 在 `~/hillstone-docker` 下写 `compose.yaml` 和 `.env`
   - 推荐直接从仓库示例复制：
   - `cp docker/hillstone-scvpn/compose.yaml.example ~/hillstone-docker/compose.yaml`
   - `cp docker/hillstone-scvpn/.env.example ~/hillstone-docker/.env`
3. 编辑 `profiles.yaml`，确认 `hillstone` 指向：

- `compose_project_dir: ~/hillstone-docker`
- `compose_file: ~/hillstone-docker/compose.yaml`
- `compose_env_file: ~/hillstone-docker/.env`
- `connect.socks_proxy_host: 127.0.0.1`
- `connect.socks_proxy_port: 1081`

同样，`connect.socks_proxy_host` 是本机 AutoSimLab 用来连代理的地址；如果你想让别的设备通过 WireGuard / 局域网复用这个 socks5，远端客户端应该填服务机的可达 IP，而不是把这里改成 `0.0.0.0`。

#### 第 5 步：补 SSH alias

在 `~/.ssh/config` 里先只补你准备先打通的 target 对应 alias，并确保：

```bash
ssh -G <alias>
```

能正确解析出：

- `hostname`
- `user`
- `port`

如果你当前走的是宿主机本地 socks5 出口，也可以先用本地 `ProxyCommand`；容器专用 ssh config 会自动生成自己的净化版本，不会直接继承宿主机的 `ProxyCommand`。

#### 第 6 步：补 target 配置

编辑 `~/Library/Application Support/autosimlab/config/net/targets.yaml`，先只保留或只认真填写一个 target，至少确认：

- `vpn_profile`
- `scheduler`
- `submit_root`
- `ssh_alias`
- `submit_command`
- `sync_command`

如果你先打通 ZSTU，至少让一个 target 形如：

```yaml
zstu_grjin:
  kind: hpc
  vpn_profile: easyconnect
  scheduler: pbs
  submit_root: ~/autosimlab-runs/zstu_grjin
  ssh_alias: zstu
  submit_command: qsub
  sync_command: rsync -avz
```

#### 第 7 步：先验证网络和资源

依次运行：

```bash
python3 scripts/autosimlab-net doctor
python3 scripts/autosimlab-net ensure <target>
python3 scripts/autosimlab resources <target> --json
```

通过标准：

- `doctor` 不再报 placeholder 配置
- `ensure <target>` 返回 `ok: true`
- `resources <target>` 能拿到队列/节点信息

如果这一步没通，不要先启动 dashboard；先把 VPN、SSH alias、target YAML 补对。

#### 第 8 步：启动项目

宿主机原版：

```bash
python3 scripts/autosimlab dashboard-session --open
```

容器版：

```bash
./AutoSimLab Container.command
```

打开：

- [http://localhost:8878](http://localhost:8878)

#### 第 9 步：补第二个 target / 第二个 VPN

当第一个 target 已经能：

- `ensure`
- `resources`
- `login`
- `submit/sync`

再去补第二个 target、第二套 VPN、以及更细的 monitoring 阈值。这样问题定位会简单很多。

### 1. 仅导出本机配置（旧链路）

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

如果这台机器平时主要跑容器版，推荐把“代码更新”和“容器重建”连在一起理解：

```bash
git pull --ff-only
./AutoSimLab Container Rebuild.command
./AutoSimLab Container.command
```

适用场景：

- 你在另一台电脑上继续开发，当前机器只是部署 / 使用
- 本机真实配置、`~/.ssh`、VPN compose 目录都不需要变化
- 只想把最新代码和容器镜像更新到位

如果你也一起分发了预构建镜像，那么部署机更新还可以走：

开发机：

```bash
git pull --ff-only
./AutoSimLab Container Rebuild.command
./export_autosimlab_core_image.command
```

部署机：

```bash
git pull --ff-only
./restore_machine_bundle.command --bundle <bundle.tar.gz.enc> --image-archive <autosimlab-core-local.tar.gz>
```

如果代码没变，只是机器本地配置变了：

- 更新 `~/Library/Application Support/autosimlab/config/net/*.yaml`
- 或恢复新的 machine bundle / config archive
- 然后运行 `./AutoSimLab Container Rebuild.command`
- 如果要把服务重新拉起来，再运行 `./AutoSimLab Container.command`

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

### 4. Docker VPN backend 迁移 checklist（旧链路）

如果你不想导出 `~/.ssh` 私钥、VPN compose 目录和 `.easyconn`，仍然可以继续使用 config-only 的旧链路。对于 `easyconnect` 或 `hillstone` 这类 `docker compose` backend，这意味着你要区分“导入 AutoSimLab 本机配置”和“重建 Docker / VPN 容器运行环境”这两件事。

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
- 如果 EasyConnect 已切到 CLI compose，再额外迁移 `~/.easyconn` 或 `.env` 中 `EC_STATE_FILE` 指向的状态文件
- 如果你的 compose 目录不在示例路径，记下旧路径

新 Mac 前置：

- 安装 Docker Desktop
- 至少启动一次 Docker Desktop
- clone 本仓库到准备长期保留的位置
- 恢复 `~/.ssh`
- 恢复 compose 工程目录；最省心的做法是仍然放在示例路径
- 如果 EasyConnect 已切到 CLI compose，恢复 `~/.easyconn` 或 `.env` 中 `EC_STATE_FILE` 指向的状态文件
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
- `connect.socks_proxy_host` / `connect.socks_proxy_port`（EasyConnect CLI）
- `connect.socks_proxy_host` / `connect.socks_proxy_port`（Hillstone）

### EasyConnect CLI 迁移方案

如果你当前还在用旧的 GUI/VNC 版 EasyConnect compose，可以按下面顺序切到 CLI 版：

1. 备份旧目录：
   - `~/easyconnect-docker`
   - 任何旧的 EasyConnect GUI/VNC 状态目录或脚本
2. 用仓库里的示例替换或新建 CLI compose 工程：
   - [docker/easyconnect-cli/compose.yaml.example](docker/easyconnect-cli/compose.yaml.example)
   - [docker/easyconnect-cli/.env.example](docker/easyconnect-cli/.env.example)
3. 在真实机器配置 `~/Library/Application Support/autosimlab/config/net/profiles.yaml` 中，把 `easyconnect` profile 改成 socks5 风格：

```yaml
easyconnect:
  kind: vpn
  backend: docker_compose
  docker_bin: /Applications/Docker.app/Contents/Resources/bin/docker
  compose_project_dir: ~/easyconnect-docker
  compose_file: ~/easyconnect-docker/compose.yaml
  compose_env_file: ~/easyconnect-docker/.env
  compose_service: easyconnect
  allow_isolation: true
  process_names: []
  portal_domains:
    - sslvpn.example.edu
  resource_ips: []
  resource_cidrs: []
  keychain_service: null
  keychain_account: null
  connect:
    socks_proxy_host: 127.0.0.1
    socks_proxy_port: 1080
```

这里的 `connect.socks_proxy_host: 127.0.0.1` 仍然是“本机 AutoSimLab 自己连本机代理”的地址；示例 compose 的监听地址已经改成默认绑定所有网卡。如果另一台设备要复用这个代理，请让远端客户端直接填服务机的可达 IP，优先推荐 WireGuard IP。

4. 把相关 target 使用的 `ssh_alias` 改成通过本地 `127.0.0.1:1080` 的 socks5 出站。
5. 运行：

```bash
python3 scripts/autosimlab-net doctor
python3 scripts/autosimlab-net ensure <target>
```

6. 如果 CLI 登录不适配你的 portal，再回退到单独的 GUI/VNC compose/profile。对当前仓库和当前机器，CLI 应当是默认主路径，GUI/VNC 只作为极少数 portal 的 fallback。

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

- 现在仍然保留 macOS 本地控制端和 launcher 这条主路径
- 同时开始提供 containerized core + `external_proxy` / `router_proxy` 的部署骨架
- 网络接入层当前围绕 GUI VPN、docker compose-backed VPN backend、以及 externally managed proxy backend 工作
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
