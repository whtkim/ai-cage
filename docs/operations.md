# AICage 0.5.0 · 部署、迁移与回滚

## 全新安装

使用 Docker Desktop、Python 3.9+、Make、Docker Compose v2+。默认项目名为
`aicage-v05`，保留 `aicage` 给旧版。首次执行 `make up` 会构建镜像并创建两个外部卷。
如需与已有桌面并存，先复制 .env.example 为 .env，设置不同的 COMPOSE_PROJECT_NAME
和 DESKTOP_PORT，例如 `aicage-dev` 和 `15305`。每个项目应使用一个独立目录。
禁止把现有项目名当作另一个项目复用。浏览器只通过本机回环访问。

| .env 设置 | 默认值 | 作用 |
|---|---|---|
| CPU_LIMIT | 4 | CPU 配额，支持小数 |
| MEM_LIMIT | 6g | 容器内存上限，非预分配 |
| SHM_SIZE | 2g | 共享内存上限 |
| RESTART_POLICY | unless-stopped | 测试时可用 no |

初始布局为 Home → Chrome → VS Code → Terminal，适用于 Webtop 单屏、能容纳四行的视口。
仅在空桌面写入初始位置；个人布局、删除的快捷方式不会因普通重启而自动重置。
桌面缩放改动时重新同步 XFCE 参数。已有旧版桌面迁移时优先保留原布局。

## 数据和版本

- 默认外部卷为 `aicage-v05-home` 和 `aicage-v05-identity`。恢复、重置用带时间的**新卷**，
  切换记录在 `.aicage/<项目名>/state.json`，记录上一次卷名。请保管该目录和 .env，两者均不入 Git。
- **不要直接使用 docker compose up**。它不会读取状态文件中的新卷和回滚镜像。
  停机和卸载容器只使用 `make down`。外部卷仍可能被手动删除或被 Docker 清理。
- `make check` 检查当前实例，`make version` 显示项目版本、镜像 ID 和应用版本。
  镜像内 `/usr/local/share/aicage/packages.tsv` 是完整包清单。Webtop 的摘要在 Dockerfile 固定，
  Chrome、VS Code 和 Debian 软件源并非快照，冷构建时具体包版本可能变化。
- 下文 CONFIRM 必须为目标项目名。涉及数据或版本切换前先保存内容，关闭应用并执行
  `make down`，管理器拒绝在线操作。命令完成后用 `make up` 启动，再执行 `make check`。
- 不要在两个项目目录里并发管理同名实例或同时运行手工 Docker 操作。

## 备份、恢复和重置

```sh
make down
make backup
make backup-list
# 以下两条按需要任选一条，不要连续执行
make restore BACKUP=<备份编号> CONFIRM=aicage-v05
make reset CONFIRM=aicage-v05
make up
make check
```

备份位于 `backups/<项目名>/<UTC时间-随机码>/`，包含 home.tar.gz、identity.tar.gz、
manifest.json、checksums.txt。默认仅当前用户可读，**未加密**，可能含登录信息、密钥等；
请另存到受保护的位置。校验和检测损坏，不证明来源可信。仅恢复自己生成且可信的备份。
不包含镜像、未保存的窗口、容器系统层手动安装的软件或宿主机文件。

恢复先校验，再解包到新卷，验证机器标识后才原子切换状态文件；旧卷保持原样。
重置先备份，再启用空用户卷，保留 identity。不要自动清理旧卷。迁移到另一台机器时，
复制备份到同名项目目录，准备相同 .env，先 make build，然后 make restore，再 make up。
中途中断的 .partial 目录、未启用的新卷不会自动清理。

## 从 7427059 迁移（仅在你决定切换时）

1. 新版用独立 checkout，先 `make build`，不要先创建目标实例。旧版仍可继续运行。
2. 选择维护时段，在**旧版目录**保存工作，执行旧版的 `make down`，不要带 -v。
3. 在**新版目录**执行 `make migrate FROM=aicage CONFIRM=aicage-v05`。
   仅支持旧版 Compose 的 `<FROM>_desktop-data` 和 `<FROM>_desktop-identity`，
   要求 Compose 标签匹配且没有活动挂载。只读归档后恢复到新卷，原卷仍在。
4. 新版 `make up` 后检查个人文件和应用。需退回时先在新版 `make down`，再从旧版启动。
   切换后新增的文件不会自动同步回旧卷。实际生产迁移需要单独安排。

## 镜像升级与回滚

日常 make up 复用现有版本。修改源码时 make build 再 make up；make build 不是版本回滚操作。
保留上一版本请使用以下流程：

```sh
make down
make backup
make update CONFIRM=aicage-v05
make up
make check
# 回退时
make down
make rollback CONFIRM=aicage-v05
make up
```

update 默认拉取固定摘要并无缓存重建，用 UPDATE_MODE=cached 可验证本地构建。
候选镜像通过包清单检查后才被选用；升级和回滚保留前一个镜像标签和 ID，不恢复数据。
升级应用可能改变个人配置格式，必要时另行恢复匹配备份。
镜像和旧卷会持续占用空间，请在验证和备份后再自行处理。

## 隔离验收

`make test` 复制构建所需源码到临时目录，不复制 .env、个人数据或备份。
自动选择随机项目和本机端口；使用 1.5 CPU、1536 MiB 内存、512 MiB 共享内存。
涵盖空卷启动、图标、DNS、软件、X11 剪贴板、外部卷保护、校验失败、恢复、迁移、
重置和缓存模式的镜像更新/回滚。结束时只清理测试项目资源。
浏览器真实串流画面、Mac 原生快捷键、Finder 和跨端图片需单独验收。
