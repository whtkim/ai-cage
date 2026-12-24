# Tailscale 出口节点

## 首次授权

1. 让出口设备保持在线，并在该设备的 Tailscale 设置中启用出口节点功能。在 Tailscale 管理后台的 Machines 页面确认已批准该设备作为出口，当前账号有权使用它。
2. 创建独立网关实例。每个桌面有独立的 Tailscale 设备身份。已有实例可以在停止后用下方的 `select` 命令指定已知节点，再登录。
3. 执行 `login`，在本机浏览器打开输出中的 `authURL`，核对设备名称并授权。如果返回 `NeedsMachineAuth`，请在管理后台批准新设备。不要分享授权链接。
4. 执行 `status`，等到 `connected` 为真。在 `nodes` 里找出 `online` 为真的出口，使用其 `address`。登录容器 15 分钟后退出，超时可重新执行 `login`。
5. 选定出口后启动。检查 `ready`、网关路由、HTTPS 和出口 IP。用出口设备当前的公网 IPv4 对照实际结果。

```sh
./aicage create remote --template base --network gateway --upstream tailscale
./aicage tailscale login remote
./aicage tailscale status remote
# 替换为列表中的 Tailscale IPv4
./aicage tailscale select remote 100.70.20.1
./aicage start remote
./aicage tailscale status remote
./aicage tailscale probe remote --public-ip
```

`probe` 默认仅测试网关、DNS 和 HTTPS。传入 `--public-ip` 才会访问 api.ipify.org。未登录、出口离线或实际选中的出口与记录不同，启动检查会失败。登录容器和运行中的出口容器互斥。仅登录时桌面仍显示已停止。`tailscale cancel remote` 关闭临时容器，保留已经授权的设备状态。

## 多实例与切换

- 另一个桌面可以选择相同或不同的节点。克隆时传入 `--upstream tailscale`，按新设备重新登录，原实例的登录卷不会被复制。
- 更换节点时先 `./aicage stop remote`，再执行 `select` 和 `start`。
- 切回命名 SOCKS5 代理时先停止实例，再执行 `./aicage proxy use remote office`。代理 `office` 需事先注册。切回直连需通过网络设置明确确认。
- 登录状态位于每个项目独立的 Docker 卷。停止、移入回收站或恢复普通桌面备份都保留该卷。永久删除实例会同时删除本地登录卷，远端设备记录可在 Tailscale 管理后台移除。

## 控制台接口

沿用本机 `POST /api/action`，要求同源、`Content-Type: application/json`、`X-AICage: 1`。除创建外均传 `name` 和 `project`。会修改状态的操作还需 `confirm` 等于实例名。

| action | 额外字段或返回值 |
| --- | --- |
| create | 保留模板、资源等字段，设置 `network=gateway`、`upstream=tailscale`，可选 `exitNode`，省略 SOCKS5 字段 |
| clone | 独立网关源实例可指定 `upstream=tailscale` 和可选的 `exitNode` |
| network | `before` 取自实例的 `net`。传 `mode=gateway`、`upstream=tailscale`、可选 `exitNode`。切回 SOCKS5 需显式传 `upstream=socks5` 及代理信息 |
| tailscaleLogin | 停机时发起授权，必要时返回 `authURL`。只有此操作会返回登录链接 |
| tailscaleStatus | 返回 `state`、`connected`、`nodes`、`exitNode` 和 `ready`。无需 confirm |
| tailscaleCancel | 关闭临时登录容器 |
| probe | 运行时检查实际出口，`publicIP: true` 时一并查询公网 IPv4 |

节点项包含 `name`、`address`、`online`、`selected` 和 `active`。前端按纯文本呈现名称。停止状态且临时容器已退出时，状态为 Stopped，重新执行登录可刷新列表。

## 隔离与验证

桌面沿用 sing-box 的 tun0 和默认拒绝策略。Tailscale 服务通过每个项目专属的 Docker 网络提供用户态 SOCKS5，1055 不发布到主机。网关拒绝私网、链路本地和尾网目标，禁用本地网络访问，固定 `killSwitch=true` 和 `allowLAN=false`。桌面端口仍仅绑定本机。镜像构建与桌面内流量是两条不同的网络路径。

```sh
python3 -m unittest scripts.test_ts_gateway
AICAGE_TS_SMOKE=1 python3 -m unittest scripts.test_ts_gateway
```

第二条命令需要 Docker 和 Tailscale 登录服务可达。它在临时注册目录中验证授权链接、未授权阻断和隔离网关，结束后清理临时容器与卷。它不会授权真实账号。上线前仍需在已授权设备上验证实际出口和掉线行为。
