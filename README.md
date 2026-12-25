# AICage 本地桌面 · 1.2.0

[1.2.0 发布说明与升级步骤](docs/v1.2.0.md) · [Tailscale 出口节点](docs/tailscale.md)

控制台支持中英文、浅色与深色主题。首次创建默认选择 GHCR 公开镜像，提供 Chromium 和网页入口。原生 Chrome、VS Code 和 AI 客户端需要选择本机原生构建。已有实例沿用固定镜像，兼容旧版全局设置。

## 从 1.0 升级与回退

1.1 新增软件中心、镜像管理、目录共享、每日自动备份和新实例默认设置。自动备份默认关闭；共享目录内的文件需要在宿主机单独备份。

先记录旧版本提交和注册目录的绝对路径。使用独立工作树试运行控制台：

```sh
git fetch origin --tags
git worktree add --detach ../aicage-1.1 v1.1.0
cd ../aicage-1.1
npm ci --prefix console
AICAGE_HOME="$PWD/.aicage/trial" ./aicage console --port 16010
```

验证后按 Ctrl+C 停止试用控制台。接入已有实例时指定原 AICAGE_HOME 绝对路径，勿同时用两个版本管理同一目录。仅启动控制台不会重建桌面或升级已有镜像。修改配置前请安排停机，使用旧版 CLI 逐个备份，并保留注册目录、外部挂载与旧镜像。

回退时停止新版控制台，返回原工作树并使用原注册目录。若切换过网络模式，先在新版中停机、切回原模式并验证启动，再回退。代码回退不撤销卷或配置变更，必要时单独恢复备份。

回退到 1.0 前，先停用自动备份并等待执行中的任务完成。旧控制台不运行调度器。保留所用镜像和挂载目录，按需提前解除新增的读写挂载。

## 本机控制台

准备 Docker、Python 3 和 npm。在项目根目录运行：

```sh
npm ci --prefix console
AICAGE_HOME=.aicage/lab10 ./aicage console --port 16000
```

访问 http://127.0.0.1:16000/ 。示例使用独立注册目录，测试时选用空闲桌面端口（如 16001）。省略 AICAGE_HOME 时管理默认注册目录中的真实实例。
控制台仅监听本机，无登录认证，请勿转发到外网。可搜索、筛选、创建、启动、停止、重启和打开桌面，查看 CPU 与内存采样。停止或重启前请保存工作。

点击实例名或实例行的齿轮打开实例管理。顶部可进入配置、网络、软件中心、镜像、文件、备份、日志与诊断、克隆和回收站操作。运行时可查看配置，停止后可编辑，保存前可核对差异，下次启动生效。侧栏「全局设置」用于设置新实例的默认值。

克隆默认只复制环境。复制个人目录需要停止源实例并输入源实例名确认，个人目录可能包含凭据。

移入回收站会保留数据和配置。永久删除需要在回收站再次输入实例名，删除个人目录和身份数据卷，保留已有备份。

### 全局设置

在侧栏点击「全局设置」，设置新建实例的镜像来源、软件模板、网络与代理端口、CPU、内存、共享内存、语言、时区、缩放和每日备份计划。默认值保存在当前注册目录的 console-defaults.json。恢复出厂默认值后需点击保存。

仅控制台的「新建实例」表单预填这些设置，创建时可单独覆盖。已有实例、克隆、CLI 创建和其他注册目录不受影响。桌面端口仍独立分配。

### 每日自动备份

在实例详情的「备份」窗口按实例时区设置每日执行时间和保留份数（1 至 90），默认关闭。控制台服务每 30 秒检查一次，浏览器可以关闭。服务关闭期间不执行，重新启动只补当天到期的任务。

首次启动成功前跳过自动备份，不记录失败，也不占用当天的备份名额。运行中的实例不会被强制停止，当天停机后再执行。新自动备份成功后只清理超出份数的旧自动备份，手动备份保留。窗口显示最近 20 条记录，失败会在实例列表提醒，当天不自动重试，可排查后手动备份。

### 软件中心

点击实例名称，打开软件中心。运行时只读，停止后可安装、升级或卸载 Geany、GIMP、Inkscape、htop 和 ripgrep。首次创建的实例请先启动一次以准备镜像。

构建使用 Docker 的网络，不经过实例的独立网关。软件中心从当前镜像构建新镜像，校验后切换，下一次启动生效。个人目录和身份数据卷不参与构建；若卸载将连带移除其他包，则保留原镜像。重复构建会占用额外磁盘空间。

### 镜像管理

点击实例名称，选择「镜像管理」。停机后可按原软件模板构建并切换镜像，构建使用 Docker 网络和缓存，不继承软件中心后装的软件。切换或回滚在下次启动生效，个人目录和身份卷保持原样。回滚镜像不会回退应用写入的数据，重要变更前请先备份。

删除仅针对本实例的闲置标签，需输入完整标签。当前版本、回滚版本及存在关联容器的镜像受保护。多个标签可能共享镜像层，列表中的大小不代表实际可释放空间。

### 文件管理

启动控制台前设置 AICAGE_SHARE_ROOT，默认是 ~/AICageShares。请使用专用目录，只在其中放置计划共享的子目录。控制台仅管理该根目录直接下属的共享目录，其他 CLI 挂载不在此处显示。

停止实例后在文件管理中选择子目录和挂载名称，启动后可在 /mnt/挂载名称 访问。默认只读，reference 始终只读。解除挂载保留宿主文件。读写模式会直接修改宿主目录，实例卷备份不包含这些文件。

支持浏览子目录和上传下载普通文件，单个文件最大 8 MiB，单目录最多 2000 项。同名上传会被拒绝，符号链接和多硬链接文件不参与传输。

### 日志与诊断

在实例详情中打开「日志与诊断」。每 3 秒刷新所选容器最近 300 行，每行最多显示 1500 字符，可暂停、搜索并下载当前筛选结果。容器移除后无历史日志。常见凭据行会被隐藏，分享前仍需检查日志内容。

健康检查仅访问本机，检查卷归属、容器状态、运行中桌面的 HTTP 响应及网关健康状态。外网连通性通过单独的网络检测确认。

### 实例网络

停止实例后，在详情的「网络设置」选择直连或独立网关。网关支持填写 SOCKS5 IPv4 地址或 host.docker.internal 与端口，也可选择 CLI 保存的命名代理。切回直连需确认关闭网关保护，配置在下次启动生效。

运行时点击「网络检测」并手动开始，检测 IPv4 解析和 HTTPS（example.com）。网关模式先检查默认丢弃规则和 tun0 路由。仅在勾选查询出口 IPv4 并手动检测时才请求 api.ipify.org，后台刷新不查询。

### 实例备份

在实例详情中选择「备份」。新实例首次启动完成并停止后才能创建备份。创建与恢复均要求停机。恢复时校验文件并切换数据卷，原卷保留，实例保持停止。恢复、删除均需输入备份编号末八位。

下载的 tar 包包含个人目录、身份卷、清单和校验文件，未加密，请妥善保管。控制台仅从本地注册目录的备份历史恢复，不直接导入下载包。

## 项目初始化与任务

在已启动的 developer 或 full 桌面上，使用对应注册目录执行：

```sh
./aicage project templates
./aicage project init studio demo --template python
./aicage project list studio
./aicage project run studio demo test
./aicage project run studio demo start
```

可选模板为 python、node、go。项目在桌面用户卷 /config/Projects/demo，
已有同名目录不会被覆盖。项目和任务名以小写字母开头，可包含小写字母、
数字、下划线和短横线，最长 63 个字符。添加 scripts/build.sh 后可用 run studio demo build。
任务通过 /bin/sh 以桌面用户身份运行，非交互，不自动注入钥匙串密钥。
仅执行可信脚本，因为它可以访问该用户的文件和共享目录。
离线验收：python3 -m scripts.check_projects 本地开发镜像标签。

## macOS 实例凭据

需可用的 macOS 登录钥匙串。示例：

```sh
./aicage secret set studio DEMO_TOKEN
./aicage secret list studio
./aicage secret run studio DEMO_TOKEN -- python3 -c 'import os; print(bool(os.getenv("DEMO_TOKEN")))'
./aicage secret remove studio DEMO_TOKEN
```

只在提示时输入值。run 支持逗号分隔的变量名，仅用于可信、非交互、短输出命令。
密钥经 stdin 传递，新进程及其子进程能读取。输出缓冲至退出后，仅替换原文匹配；
命令自身仍可能写入日志、文件或发送数据。不要给不可信程序注入密钥。
模板和克隆不复制此处注册的密钥。完整克隆仍会复制应用自身保存的登录资料。
先删除密钥再 purge。原有代理配置和第三方桌面登录不在该功能范围内。

## 软件组合

`./aicage create studio --template full --start` 新建带开发工具及三个桌面应用的实例。
base 为默认桌面；developer 增加 Git、SSH、Node.js、npm、pnpm、Python、pip、uv、Go 和 gopls；
ai 增加 Claude Desktop、ChatGPT 和 Antigravity App；full 包含两组。已有同名自定义模板优先。
首次构建需联网。未额外安装 Java 或 AI 命令行工具。登录由用户在各自桌面完成。

## 备份、恢复与迁移

先保存工作并停止目标。备份覆盖用户卷和身份卷，不含宿主机挂载、实例配置、代理和镜像。
备份位于注册目录的 backups/项目ID 下，未加密。恢复校验通过后写入新卷，保留旧卷。

```sh
./aicage stop work
./aicage backup work
./aicage backup-list work
./aicage restore work --backup BACKUP_ID --confirm work
./aicage doctor work
./aicage start work
```

reset work --confirm work 会先备份，再换空用户卷并沿用原身份。
remove work 将已停止实例标为移除，保留端口和数据；recover work 撤销移除。
purge work --confirm work 仅用于已移除实例，删除注册记录及归属该项目的全部用户卷和身份卷
（含历史卷）。备份文件保留，但删除注册后不能直接用同名新项目恢复；请先核对项目 ID。

旧版迁移前停止源实例，确认源项目名和网络策略。目标须是新名称；迁移不删除源卷。
旧 Compose 卷示例：`./aicage migrate imported --from-project legacy --confirm legacy --network direct`。
托管卷另加 `--from-state /absolute/path/to/state.json`。网关目标需指定自己的代理。
迁移保留机器身份，不要让源和目标同时运行。检查目标配置后单独启动。
迁移中断会阻止目标启动；核对源卷后使用新目标名重试。

隔离验收：`make test` 和 `python3 scripts/test_lifecycle.py`。后者会创建并清理独立临时实例。

## 本地镜像、模板与克隆

```sh
./aicage template create work dev-base
./aicage template list
./aicage template inspect dev-base
./aicage create dev --template dev-base --cpu 4 --start
./aicage clone work clean --start
./aicage stop work
./aicage clone work copy --mode full --include-private
```

源实例至少启动过一次。模板和默认环境克隆固定本地镜像 ID，只继承 CPU、内存、
共享内存、时区、语言、缩放与网络模式。网关目标请另指定 --proxy、--proxy-port 或 --upstream tailscale。

### Tailscale 出口节点

独立网关支持 SOCKS5 和 [Tailscale Exit Node](docs/tailscale.md)。旧实例沿用原来的 SOCKS5 配置。
每个桌面单独授权，可共用同一台出口设备。先创建并登录，再从节点列表选择在线地址。

```sh
./aicage create remote --network gateway --upstream tailscale
./aicage tailscale login remote
# 在浏览器完成 authURL 授权
./aicage tailscale status remote
# 把示例地址换成 nodes 中在线出口的 address
./aicage tailscale select remote 100.70.20.1
./aicage start remote
./aicage tailscale probe remote --public-ip
```
不继承用户卷内的自定义布局、插件、凭据或共享挂载；不包含容器可写层临时安装的软件。
完整克隆离线复制整个用户卷（包括登录状态、密钥），不复制身份卷，首次启动生成新身份。
新构建按 desktop 内容和版本复用本机镜像；模板不是镜像备份，删除本机镜像后可能失效。

## 命名代理、共享目录、资源监控

```sh
./aicage proxy add office --port 10808
./aicage proxy list
./aicage create studio --network gateway --proxy office
./aicage mount add studio shared /Users/example/Shared --rw
./aicage mount add studio reference /Users/example/Reference
./aicage start studio
./aicage mount check studio
./aicage network-check studio
./aicage stats studio --json
```

代理默认使用 host.docker.internal 的 SOCKS5 服务。加 --username 后交互输入密码。
代理配置和运行时网关配置在注册目录下以受限权限明文保存，勿提交或共享该目录。
停机后可用 `proxy use studio office` 更换命名代理；已引用的代理禁止删除。
挂载到 /mnt/别名，默认只读，reference 固定只读。读写挂载会直接修改宿主机文件。
停机后 `mount remove studio shared` 只移除映射。用 `mount list studio` 查配置。
stats 显示运行容器的资源快照，网关实例的网络流量只在 net 行显示，Block I/O 不是磁盘占用。

## 实例 CLI

在仓库根目录运行，需 Python 3.9+ 和 Docker Compose v2。默认注册目录为
`~/.aicage`，可用 `AICAGE_HOME` 选择独立目录。实例配置使用 JSON，
存储在 instances/名称/instance.json，运行状态在 runtime/项目名 下。
CLI 不导入旧的 PROFILE 或项目 .env。新实例的主目录和身份卷在创建时分配，
首次启动时初始化桌面及 machine-id。未传端口时从 3001 起分配。

```sh
./aicage create work --start
./aicage create dev --network gateway --proxy-port 10808 --start
./aicage list --json
./aicage doctor work
./aicage network-check dev
./aicage stop work
./aicage config set work resources.cpu 4
./aicage start work
./aicage open work
```

stop 删除容器和临时网络，保留实例记录、端口和数据卷，容器可写层不保留。
restart 执行 stop 后再 start。启动失败时保留已注册配置，可修复后执行 start。
每个实例的操作加锁；list 显示容器状态，网络连通性请单独执行 network-check。
测试可在子 shell 中设置 `export AICAGE_HOME="$PWD/.aicage/lab08"`，与日常实例分离。
运行 `python3 -m unittest scripts.test_instances` 检查注册和端口逻辑。

## 旧版 Makefile 多桌面网络模式

每个实例使用独立的 `.env.<名称>`，项目名、端口、主目录卷和身份卷按实例隔离。
例如创建以下两个本地配置文件（不提交到 Git）：

```dotenv
# .env.direct
COMPOSE_PROJECT_NAME=ac07-direct
DESKTOP_PORT=15307
DESKTOP_HOSTNAME=ac07-direct
NETWORK_MODE=direct
```

```dotenv
# .env.gateway
COMPOSE_PROJECT_NAME=ac07-gateway
DESKTOP_PORT=15308
DESKTOP_HOSTNAME=ac07-gateway
NETWORK_MODE=gateway
PROXY_HOST=host.docker.internal
PROXY_PORT=10808
DNS_DOH_SERVER=1.1.1.1
```

```sh
make PROFILE=direct up
make PROFILE=gateway up
make PROFILE=gateway network ports
make PROFILE=gateway check dns-check proxy-check
make PROFILE=direct network-check
```

其他名称同理。所有管理命令都要带对应 PROFILE；不指定时使用默认 .env。
勿直接执行 docker compose up，基础 Compose 只有直连服务。不同网络模式须用不同项目名。
按需设置 EXPOSE_PORTS=5173:5173,18080:8080，仅绑定本机 TCP。共享路径显式配置，避免跨项目复用。

gateway 使用独立 sing-box 网关、IPv4 DoH、SOCKS5 和默认拒绝的出站防火墙。
PROXY_HOST 可用宿主机别名或 IPv4；可选 PROXY_USERNAME 和 PROXY_PASSWORD 必须成对配置。
配置文件和 .aicage 内的代理凭据是明文，请限制访问。宿主机 SOCKS5 自身的分流由宿主机决定。
代理故障不会切换直连。网关模式关闭 Docker 自动重启，Docker 重启后用相应 PROFILE 重新 up。
修改网关配置前保存工作，先以旧配置执行 make PROFILE=gateway down，再修改并 up。
脚本 scripts/test-network.py 仅用于上述专用测试实例，会临时中断网关公网连接。

**从 V0.4 升级请先阅读 [迁移与恢复手册](docs/operations.md)，不要先运行 make up。** 新版采用不同项目名和外部卷，不会自动接管旧桌面。

全新部署需要 Python 3.9+、Make 和 Docker Compose v2+。在 macOS 上启动 Docker Desktop，在项目根目录执行 `make up`，等待数秒，
用 Chrome 访问 http://127.0.0.1:3000/ 或执行 `make open`。

使用 LinuxServer Webtop（Debian XFCE + Selkies）。默认无登录密码，仅绑定本机回环地址。
不要将端口转发到外网。可复制 .env.example 为 .env 修改端口和时区，再执行 `make up`。

- `make status` / `make logs`：查看状态和日志
- `make shell`：以桌面用户进入终端
- `make restart`：重启桌面，会结束当前会话
- `make down`：停止并移除容器，保留 /config 数据卷
- `make build`：构建镜像

重建前保存工作。用户目录 /config 和机器标识 /var/lib/aicage 分卷持久化，系统软件请写入 desktop/Dockerfile。
请通过 Makefile 管理；直接运行 Compose 会绕过恢复后的卷选择和镜像版本锁。

- `make test`：在随机项目、临时目录和空卷中进行独立验收，不使用当前 .env。
- `make version`：查看镜像 ID、软件版本和选中的卷。
- `make down && make backup`：停机后备份两个卷；`make backup-list` 列出备份。
- 恢复、重置、升级与回滚均需明确指定 CONFIRM，详见[操作手册](docs/operations.md)。

## V0.2 中文桌面

修改 .env 后执行 `make up`（先保存工作），浏览器重新加载。仅 restart 不会更新环境变量。
运行 `make check` 检查服务中的字体、输入模块、分辨率和 XFCE。浏览器端需另测。

- 默认 INPUT_MODE=host，在 Mac 切换拼音，直接向 Mousepad 输入文字。INPUT_SYNC=true
  为 GTK 3 启用 X11 Unicode 同步。遇到兼容问题可设为 false，Qt 和 GTK 4 不走此模块。
- INPUT_MODE=fcitx5 改用 Linux 拼音。Mac 切到英文，Linux 中 Ctrl+Space 切换；
  如果 macOS 拦截快捷键，使用 Linux 托盘输入法菜单。已有 Fcitx5 profile 保留。
- Chrome 打开 http://127.0.0.1:3000/ 后，按需允许该站点使用剪贴板。
  页面有焦点时在 Mousepad 和 Mac 编辑器之间用 Cmd+C / Cmd+V 测试多行文本；
  终端使用菜单或 Ctrl+Shift+C/V。若浏览器限制自动同步，使用左侧剪贴板面板。
  开启同步会在宿主机和桌面间传递复制的文本，包括敏感内容。可设 CLIPBOARD_ENABLED=false 关闭。
- DESKTOP_SCALE=2 为 Retina，普通屏或高负载时改为 1。保持浏览器缩放 100%；
  连接后 make check 显示的屏幕宽高应接近网页视口宽高乘以倍率。DESKTOP_FPS 默认 60，
  DESKTOP_CRF 默认 20。浏览器已保存的串流偏好可能覆盖初始值。
- 默认不挂载 Mac 文件夹；中文字体、输入模块和 Mousepad 随镜像安装，个人文件仍在 /config。

## Chrome 与桌面快捷方式（原生版）

桌面上的 Chrome 使用官方稳定版，Terminal 启动 xfce4-terminal。File System 和 Trash 仅隐藏图标。
首次登录时 aicage-launchers 会在 /config/Desktop 创建快捷方式；不会在每次重启时恢复用户已删除的图标。
应用菜单仅显示图标。Chrome 的产品名和浏览器内部品牌不变。

Chrome 和 Chromium 的桌面、菜单及 Chromium 网页入口共用 `aicage-browser`。
从 GHCR 拉取 1.2.0 后，控制台会在本机构建启动器层。已固定的旧镜像需要更新镜像后才能使用新启动器。
升级时只迁移与旧模板一致或校验通过的快捷方式，保留已删除和自行编辑的图标。

| 实例配置 | Compose 环境变量 | 默认值 | 说明 |
|---|---|---|---|
| `desktop.graphics` | `GRAPHICS_MODE` | `auto` | 自动选择，也可以指定 `software`、`hardware` 或 `default` |
| `desktop.threads` | `SOFTWARE_RENDER_THREADS` | 1 | llvmpipe 线程数，范围 1 到 16。提高线程数可能改善动画流畅度，同时增加 CPU 占用 |
| `desktop.fps` | `DESKTOP_FPS` | 30 | Selkies 传输帧率上限，范围 8 到 120，网页自身的绘制帧率独立 |

在控制台停止实例后编辑配置并启动。CLI 创建时可指定 `--graphics auto --threads 1 --fps 30`。
自动模式要求容器已映射且当前用户可读写 Linux DRM 渲染设备，并在独立临时配置下通过 WebGL 1 和 2 像素检查。
检测失败时自动使用软件模式。显式硬件模式检测失败会退出，可在桌面终端执行
`aicage-webgl /usr/bin/chromium` 或 `aicage-webgl /usr/bin/google-chrome-stable` 诊断。
软件模式设置 `LIBGL_ALWAYS_SOFTWARE` 和 `LP_NUM_THREADS`，使用 `--ignore-gpu-blocklist` 跳过图形兼容性限制。
遇到渲染异常时选择 `default` 恢复浏览器默认图形策略。各模式沿用个人目录和浏览器沙箱。
在宿主机运行 `python3 scripts/desktop_usage.py 容器名 --duration 60` 可分组采集 CPU、内存和限流。100% 代表一个 CPU 核，进程 RSS 相加会重复计算共享页。

docker/chrome.json 以 https://github.com/moby/profiles/blob/main/seccomp/default.json 为基础，
追加 4 条受参数限制的 clone/unshare 规则，让 Chrome 在 amd64/arm64 桌面使用命名空间沙箱。
规则作用于整个 desktop 容器，未授予 SYS_ADMIN，也未关闭 Chrome 沙箱。升级 Docker 时需复核此配置。
若要回退，删除 compose.yaml 的 security_opt 配置并重新创建容器；届时 Chrome 可能无法启动。

## 共享目录

在 .env 中填写已存在且 Docker Desktop 可访问的绝对路径，留空关闭。示例：

```dotenv
AICAGE_SHARED_DIR=/Users/example/Shared
AICAGE_WORKSPACE_DIR=/Users/example/Project
AICAGE_WORKSPACE_MODE=rw
AICAGE_REFERENCE_DIR=/Users/example/Reference
AICAGE_MOUNT_DOCS_DIR=/Users/example/Docs
AICAGE_MOUNT_DOCS_MODE=ro
```

依次挂到 /mnt/shared、/mnt/workspace、/mnt/reference、/mnt/docs。
Shared 默认 rw，可设 AICAGE_SHARED_MODE=ro；Reference 固定只读，其他默认只读。
自定义名称用大写字母开头，后续可用大写字母、数字、下划线，共最多 40 字符。
不要挂载密钥、用户主目录或相互嵌套的路径。rw 下的修改和删除会直接影响 Mac 原件。
宿主机文件不进入 AICage 备份，须另外备份。

运行 `make mounts` 预览，保存桌面工作后 `make up` 应用，再用 `make mounts-check` 校验。
`make shared` 在 Finder 打开 Shared，Linux 桌面也有同名入口。VS Code 可打开 /mnt/workspace。
移除挂载时清空对应变量，再运行 `make up`。重启不会重新加载挂载配置。

## 剪贴板、文件传输、实例设置

浏览器建议使用 Mac 原生 Chrome，访问 http://127.0.0.1:3000/ 后点击桌面并允许站点剪贴板权限。
浏览器已保存的偏好可能覆盖初始值。若不同步，打开左侧「剪贴板」，检查发送、接收、无缝同步和图像支持。
不要在不信任的桌面开启自动同步。剪贴板可能包含密码。终端粘贴含换行的命令前请核对内容。

- 文本：Mac 复制 → 桌面应用 Cmd+V；反向在桌面 Ctrl+C → Mac Cmd+V。
  终端使用 Ctrl+Shift+C/V 或菜单。内置浏览器的模拟按键不代表原生 Cmd+V。
- 图像：CLIPBOARD_IMAGES=true。优先使用 PNG 截图和支持粘贴图片的应用。单张图片按图像处理。
- 拖入普通文件或用 Cmd+V 粘贴浏览器提供的文件，每批 1–64 个，按顺序上传至独立的 ~/Transfers/Paste-…。
  同名自动编号，顶部显示总字节进度。中途失败时，已经上传的文件仍保留。单张图片粘贴沿用图片剪贴板。
  反向可在 Linux 文件管理器将文件复制到 ~/Transfers，再用网页侧栏「文件」下载。
  FILE_TRANSFERS=upload,download；可只开 upload、download 或设 none。关闭 CLIPBOARD_ENABLED
  不会单独关闭侧栏文件传输。目录上传和大文件优先使用侧栏。
- Finder 文件剪贴板：在 **Mac 项目目录** 运行以下命令，需要 Python 3、Xcode Command Line Tools 和 Docker。
  - Finder 复制普通文件 → make files-in → Linux 文件管理器中用「编辑 → 粘贴」。
    不要再用浏览器快捷键重复上传。临时副本存于 Linux ~/Transfers/。
  - Linux 文件管理器复制 /config 下的文件 → make files-out → Finder Cmd+V。
    Mac 副本存于 ~/Downloads/AICage/。仅在命令执行时处理文件列表，不监听，不共享整块磁盘。
  - 每批最多 64 个普通文件且合计不超过 128 MiB。仅复制内容和文件名，不保留执行权限。
    同批文件名需唯一，不支持文件夹。粘贴后按需清理两端中转目录。

.env 中 DESKTOP_LANG 支持 en_US.UTF-8、zh_CN.UTF-8；TZ 示例 Asia/Shanghai、Asia/Tokyo。
DESKTOP_HOSTNAME 是容器主机名，不改变用户名和网址。每个 Compose 项目使用独立 identity 卷，
第一次启动生成 machine-id；后续加载同一值，D-Bus 与系统一致。更改 hostname 不重置 machine-id。
常规重建保留两个外部卷，Compose down -v 不删除它们；Docker volume prune 等操作仍有风险。不要把同一个标识卷挂给不同实例。
DNS_IPV4_ONLY=true 时，系统解析器使用回环 DNS 转发器过滤 AAAA，A 查询经 Docker DNS。
应用自带的 DoH/自定义 DNS 不在系统解析器范围内。false 恢复 Docker DNS，不会开启 IPv6 接口。
修改配置后 make up 并刷新网页。Selkies 客户端补丁依赖当前版本的代码结构，升级底座时需复测。
