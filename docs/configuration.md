# 配置与兼容性

`TEAMSPEAK_CLIENTS` 是单行 JSON 数组，默认为空。每个对象对应一个客户端。修改后重启 NoneBot。

```dotenv
TEAMSPEAK_CLIENTS=[{"self_id":"demo","address":"127.0.0.1:9987","channel_id":2}]
```

| 字段 | 默认值 | 用途 |
| --- | --- | --- |
| `self_id` | 必填 | NoneBot 内唯一的机器人标识，也用于身份文件名 |
| `address` | 必填 | 域名或 IP，可附带 UDP 端口，默认 9987 |
| `direct` | `false` | 启用后仅通过系统 DNS 或 hosts 解析地址，跳过 TeamSpeak 昵称、SRV 和 TSDNS 查询 |
| `nickname` | `NoneBot` | 服务器显示昵称 |
| `channel_id` | 无 | 正整数。省略时跟随当前频道 |
| `server_password` | 无 | 服务器密码 |
| `channel_password` | 无 | 目标频道密码 |
| `identity_file` | `.teamspeak/<self_id>.identity` | 相对于工作目录或使用绝对路径 |
| `security_level` | 8 | 首次生成身份的安全等级，范围 0 到 20 |
| `connect_timeout` | 20 | 连接超时秒数 |
| `reconnect_interval` | 5 | 重试初始间隔秒数，连续失败时翻倍，通常上限 60 秒 |

每个客户端同时只在一个频道。指定频道后，如果机器人被移走，其他频道的文字收发会停用，私聊仍可用。监听多个频道时，为每个客户端配置不同的标识、昵称和身份文件。

身份文件包含私钥，首次生成后会复用。请备份它，避免提交身份文件、密码和含配置的调试日志。更换身份或跨 TS3、TS6 迁移后，请重新核对 UID 权限。

## 本机和 Docker 互联

根据 **Bot 所在的网络** 选择地址。示例假设 TeamSpeak 监听 UDP 9987，宿主机映射为 `10087:9987/udp`。

| Bot 所在位置 | TeamSpeak 所在位置 | `address` |
| --- | --- | --- |
| 本机 | 同一台主机 | `127.0.0.1:9987` |
| 本机 | Docker 已发布端口 | `127.0.0.1:10087` |
| Docker | 宿主机 | `host.docker.internal:9987` |
| Docker | 同一 Docker 网络的另一个容器 | `teamspeak:9987` |
| 本机或 Docker | 远端服务器 | `voice.example.com:9987` |

本机和容器内网建议设置 `"direct":true`，每次重连都会重新解析主机名，优先使用 IPv4。需要 TeamSpeak 服务发现时保留默认值。容器内的 `127.0.0.1` 指向容器自身。

### 两个容器连接同一个网络

已有 TeamSpeak 容器时，先查出它所在的用户自定义网络和别名。将命令中的 `ts-server` 换成实际容器名。

```sh
docker inspect -f '{{json .NetworkSettings.Networks}}' ts-server
```

假设网络名是 `voice_default`，服务名或网络别名是 `teamspeak`。在本项目根目录复制 `.env.docker.example` 为 `.env`，已有配置时只合并需要的字段。

```dotenv
DRIVER=~none
TS_NETWORK=voice_default
TEAMSPEAK_CLIENTS=[{"self_id":"demo","address":"teamspeak:9987","direct":true,"nickname":"NoneBot"}]
```

使用支持 `env_file.format: raw` 的 Docker Compose，新建 Bot 容器并加入现有网络。

```sh
docker compose -f compose.yaml -f compose.network.yaml up -d --build
docker compose -f compose.yaml -f compose.network.yaml logs -f bot
```

不同 Compose 项目也可以共用这个网络。若已有服务只连接 Docker 默认的 `bridge`，可用 `docker network create voice-net` 创建网络，再用 `docker network connect --alias teamspeak voice-net ts-server` 追加连接，并将 `TS_NETWORK` 改成 `voice-net`。长期部署建议在服务端 Compose 文件中也声明该网络，以便重建时自动加入。

[Docker 服务间通信](https://docs.docker.com/compose/how-tos/networking/)使用容器内的 UDP 端口，不依赖宿主机端口映射。Bot 主动建立连接，回包走同一个 UDP 套接字，无需为 Bot 配置 `ports`。登录后可在同一频道发送 `@NoneBot /ping` 验证收发。

### Bot 单独运行在 Docker

如果服务器运行在宿主机，把 `address` 改为 `host.docker.internal:9987`，确认服务器监听容器可达的接口并允许相应 UDP 流量。连接其他主机时改为实际地址。两种情况都可以直接运行以下命令。

```sh
docker compose up -d --build
docker compose logs -f bot
```

镜像运行 `examples/bot.py`，默认身份文件保存在挂载到 `/app/.teamspeak` 的 `identities` 命名卷。重建容器时保持 Compose 项目名和 `self_id` 不变，避免用 `down -v` 删除身份卷。已有本地身份需要单独迁移并允许容器用户 UID 10001 读写，镜像不会打包本机的私钥或 `.env`。

## 已验证的服务器

以下版本均通过频道和私聊双向收发测试。连接时自动识别版本，可通过 `bot.server_version` 查看。

| 服务端 | 构建号 | 测试频道 |
| --- | --- | --- |
| TS3 3.13.9 | 1794240694 | 默认频道、同时启用服务器密码和频道密码的非默认频道 |
| TS3 3.13.8 | 1779874471 | 默认频道 |
| TS6 6.0.0-beta15 | 1796926782 | 指定非默认频道 |

其他版本未验证。遇到错误 `781` 时，检查目标频道编号和频道密码。
