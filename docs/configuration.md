# 配置与 Docker 部署

在项目的 `.env` 中设置 `TEAMSPEAK_CLIENTS`。它是单行 JSON 数组，每个对象会启动一个客户端。留空数组 `[]` 时不创建连接。修改配置后重启 NoneBot。

## 加入指定频道

下例登录有入服密码的服务器并加入需要密码的频道 2。没有密码时删除相应字段，使用默认频道时省略 `channel_id`。

```dotenv
TEAMSPEAK_CLIENTS=[{"self_id":"demo","address":"voice.example.com:9987","nickname":"NoneBot","server_password":"替换为入服密码","channel_id":2,"channel_password":"替换为频道密码"}]
```

固定频道后，如果机器人被移到其他频道，适配器会停止收发其他频道的文字消息，私聊仍然可用。遇到错误 `781` 时先核对频道编号和频道密码。

## 多客户端与身份文件 {#identities}

一个客户端同时只能加入一个频道。监听两个频道时，分别设置标识、昵称和目标频道。

```dotenv
TEAMSPEAK_CLIENTS=[{"self_id":"lobby","address":"voice.example.com","nickname":"LobbyBot","channel_id":1},{"self_id":"games","address":"voice.example.com","nickname":"GameBot","channel_id":2}]
```

适配器会随安装引入 [Localstore](https://nonebot.dev/docs/best-practice/data-storing)，无需手动注册。每个客户端按以下顺序选择身份。

1. 配置 `identity` 时直接使用私钥，不读写身份文件。适合通过部署环境注入已有身份。不要同时配置 `identity_file`。
2. 配置 `identity_file` 时使用指定文件。文件不存在时会生成并保存新身份。
3. 两项都省略时，先查找旧版的 `.teamspeak/<self_id>.identity`。找到后原地复用，不复制或删除。迁移时请保留旧文件，或将 `identity_file` 指向备份。
4. 没有旧文件时，使用 Localstore 数据目录下的 `teamspeak/<摘要>.identity`。摘要是 `self_id` 的 UTF-8 字节的 SHA-256 十六进制值。首次启动生成身份，重启时复用。

在机器人项目中运行 `nb localstore`，查看 `Data Dir`。默认情况下，同一系统用户的多个项目可能共享数据目录，使用相同 `self_id` 的机器人也会共享默认身份。要隔离项目，可以在各自的 `.env` 中设置 `LOCALSTORE_USE_CWD=true`，将新身份保存在项目的 `data/teamspeak/` 下。此设置影响所有使用 Localstore 的插件。仅需隔离单个客户端时，建议指定 `identity_file`。

身份私钥决定客户端 UID。请备份私钥并将其排除在版本控制之外。更换 `self_id` 或数据目录前，先确认新路径能读取原身份，避免生成新 UID 后失去原有权限。

## 客户端配置项

| 字段 | 默认值 | 用途 |
| --- | --- | --- |
| `self_id` | 必填 | NoneBot 内唯一的机器人标识，用于计算默认身份文件名 |
| `address` | 必填 | 域名或 IP，可附带 UDP 端口，默认 9987 |
| `direct` | `false` | 启用后仅通过系统 DNS 或 hosts 解析地址，跳过 TeamSpeak 昵称、SRV 和 TSDNS 查询 |
| `nickname` | `NoneBot` | 服务器显示昵称 |
| `channel_id` | 无 | 正整数。省略时跟随当前频道 |
| `server_token` | 无 | 登录时提交给服务器的一次性权限密钥 |
| `server_query` | 无 | 独立的 ServerQuery 管理账号配置 |
| `server_password` | 无 | 服务器密码 |
| `channel_password` | 无 | 目标频道密码 |
| `identity` | 无 | 已有的 TeamSpeak 客户端身份私钥，与 `identity_file` 互斥 |
| `identity_file` | 无 | 相对于工作目录或使用绝对路径 |
| `security_level` | 8 | 首次生成身份的安全等级，范围 0 到 20 |
| `connect_timeout` | 20 | 连接超时秒数 |
| `reconnect_interval` | 5 | 重试初始间隔秒数，连续失败时翻倍，通常上限 60 秒 |

只收发消息时可省略 `server_token` 和 `server_query`。需要授予权限或连接独立管理账号时，参见[管理员与 ServerQuery](admin.md)。

## Docker 部署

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

如果两个服务来自不同 Compose 项目，让它们加入同一用户自定义网络，并将 `TS_NETWORK` 设置为该网络名。

[Docker 服务间通信](https://docs.docker.com/compose/how-tos/networking/)使用容器内的 UDP 端口，不依赖宿主机端口映射。Bot 主动建立连接，回包走同一个 UDP 套接字，无需为 Bot 配置 `ports`。登录后可在同一频道发送 `@NoneBot /ping` 验证收发。

### Bot 单独运行在 Docker

如果服务器运行在宿主机，把 `address` 改为 `host.docker.internal:9987`，确认服务器监听容器可达的接口并允许相应 UDP 流量。连接其他主机时改为实际地址。两种情况都可以直接运行以下命令。

```sh
docker compose up -d --build
docker compose logs -f bot
```

镜像运行 `examples/bot.py`，并将 `LOCALSTORE_DATA_DIR` 设为 `/app/.teamspeak`。新身份保存在 `identities` 命名卷的 `teamspeak/` 子目录，旧身份仍从卷根目录读取。重建容器时保持 Compose 项目名和 `self_id` 不变，避免用 `down -v` 删除身份卷。已有本地身份需要单独迁移并允许容器用户 UID 10001 读写，镜像不会打包本机的私钥或 `.env`。

### 在容器中使用 SSH Query {#docker-ssh}

先按[主机公钥校验](admin.md#host-keys)准备 `known_hosts`。在仓库根目录创建 `compose.query.yaml`，将文件只读挂载给 Bot。

```yaml
services:
  bot:
    volumes:
      - ./known_hosts:/app/known_hosts:ro
```

把下列设置合并到 `.env`，在同一网络内使用服务名。确保容器用户能读取文件，公钥记录中的地址与 `server_query.host` 和端口匹配。

```dotenv
TS_NETWORK=voice_default
TEAMSPEAK_CLIENTS=[{"self_id":"demo","address":"teamspeak:9987","direct":true,"server_query":{"host":"teamspeak","password":"替换为 Query 密码","server_id":1,"known_hosts":"/app/known_hosts"}}]
```

```sh
docker compose -f compose.yaml -f compose.network.yaml -f compose.query.yaml up -d --build
```

仓库镜像默认只运行 `/ping` 示例。启用 Query 后还需加载调用管理接口的插件，才能执行管理命令。

## 能连接 Query 但机器人无法上线

分别检查语音 UDP 和 Query TCP。SSH 登录成功只能说明管理端口可达。若 Bot 在宿主机运行，先确认发布规则含 `/udp`，再检查 Docker 虚拟机是否把 UDP 端口转发到了宿主机。也可以将 Bot 和服务端放入同一 Docker 网络，直接连接服务名和容器端口。
