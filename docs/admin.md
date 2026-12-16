# 管理员与 ServerQuery

先用 `/ping` 确认机器人已登录，再根据操作选择身份。两种配置可放在同一个 `TEAMSPEAK_CLIENTS` 对象中。

| 你要做什么 | 使用的身份 | 配置 | 插件接口 |
| --- | --- | --- | --- |
| 为机器人加入权限组 | 当前 TeamSpeak 客户端 | `server_token` | 登录时自动提交，或手动调用 `use_privilege_key` |
| 用已获得的权限执行客户端命令 | 身份文件对应的客户端 | 无需重复提交密钥 | `client_command` |
| 管理用户、频道、权限组或服务器实例 | 独立的 Query 账号 | `server_query` | `server_query` |

**三种凭据各有用途。** `server_password` 用于加入服务器，`server_token` 是一次性权限密钥，`server_query.password` 是 Query 账号的登录密码。Query 账号的权限不会授予机器人或发送聊天消息的人。

## 管理员与权限密钥

### 登录时兑换

从目标服务器获取对应权限组的密钥。首次建服时的 Server Admin 密钥可授予服务器管理员权限。日常使用建议为机器人创建只含所需权限的组。

在现有客户端配置中加入 `server_token`，保留原来的 `self_id` 和身份文件。下面是一份完整示例。

```dotenv
TEAMSPEAK_CLIENTS=[{"self_id":"demo","address":"127.0.0.1:9987","nickname":"NoneBot","server_token":"替换为一次性权限密钥"}]
```

重启机器人，在 TeamSpeak 客户端查看机器人的服务器组，或用下文的 [Query 验证示例](#verify-groups)核对成员身份。仅看到机器人上线无法确认授权成功。

确认后从配置中删除 `server_token`，备份当前使用的[身份私钥](configuration.md#identities)。同一进程首次连接成功后，自动重连会省略密钥。重启进程会重新读取配置。

### 在线兑换

如果机器人已经在线，可省略 `server_token`，从可信的配置来源读取密钥并执行一次。不要同时用两种方式提交同一枚密钥。以下片段均在已获得 `bot: Bot` 的异步函数中运行。

```python
import os

await bot.use_privilege_key(os.environ["TS_PRIVILEGE_KEY"])
```

`TS_PRIVILEGE_KEY` 是此示例自行读取的进程环境变量。不要在聊天中传入密钥，消息原文可能进入日志。兑换成功后可用 `await bot.client_command("servergrouplist")` 查询可见组。组列表本身不代表机器人已加入其中的每个组。

## 配置 ServerQuery

在目标服务端启用 SSH Query，准备 Query 用户名和密码。TS3 官方容器可设置 `TS3SERVER_QUERY_PROTOCOLS=ssh`，同时启用两种协议可设为 `raw,ssh`。TS6 官方容器可设置 `TSSERVER_QUERY_SSH_ENABLED=1`。参见 [TS3 镜像说明](https://hub.docker.com/_/teamspeak)和 [TS6 配置参考](https://github.com/teamspeak/teamspeak6-server/blob/main/CONFIG.md)。

### 主机公钥校验 {#host-keys}

适配器用密码登录 SSH，并校验服务端主机公钥。先从服务器管理员或控制台取得可信指纹，再在机器人运行环境中获取候选公钥。以下命令以本机服务为例。

```sh
ssh-keyscan -p 10022 127.0.0.1 > teamspeak-hosts.candidate
ssh-keygen -lf teamspeak-hosts.candidate
```

逐条核对指纹，只将已验证的记录保存到工作目录下的 `known_hosts`。主机字段应为 `[127.0.0.1]:10022`。如果机器人使用容器服务名 `teamspeak`，应核对并保存 `[teamspeak]:10022` 对应的记录。参见[容器挂载方法](configuration.md#docker-ssh)。

### SSH 配置示例

```dotenv
TEAMSPEAK_CLIENTS=[{"self_id":"demo","address":"127.0.0.1:9987","server_query":{"host":"127.0.0.1","port":10022,"username":"serveradmin","password":"替换为 Query 密码","known_hosts":"./known_hosts","server_id":1}}]
```

| `server_query` 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `host` | 必填 | Query 主机名或 IP，单独填写，不带协议和端口 |
| `username` | `serveradmin` | 可换成权限更小的专用账号 |
| `password` | 必填 | Query 账号的非空密码 |
| `protocol` | `ssh` | 支持 `ssh` 和 `raw` |
| `port` | SSH 为 `10022`，Raw TCP 为 `10011` | Bot 可访问的 TCP 端口 |
| `known_hosts` | 运行用户的 `~/.ssh/known_hosts` | 仅 SSH 使用。自定义相对路径以工作目录为准 |
| `server_id` | 按语音端口选服 | 目标虚拟服务器的正整数编号 |
| `timeout` | `10` | 建连、登录、选服和执行命令的总超时秒数，须大于零 |

### TS3 Raw TCP

仅在可信隔离网络或加密隧道内使用。Raw TCP 会明文传输密码和命令。服务端须已开启 Raw Query。

```dotenv
TEAMSPEAK_CLIENTS=[{"self_id":"demo","address":"127.0.0.1:9987","server_query":{"protocol":"raw","host":"127.0.0.1","password":"替换为 Query 密码","server_id":1}}]
```

## 验证登录和权限组 {#verify-groups}

机器人上线时只建立客户端连接。首次调用 `server_query` 才会验证 Query 凭据。先用只读命令核对实例和目标虚拟服务器。

```python
# 实例级查询跳过选服，需具备列出虚拟服务器的权限
servers = await bot.server_query("serverlist", instance=True)

# 以下命令使用配置选定的虚拟服务器
info = (await bot.server_query("serverinfo"))[0]
server_id = info["virtualserver_id"]
```

设置 `server_id` 时适配器发送 `use sid=…`。省略时按 `address` 中的 UDP 端口发送 `use port=…`，默认 9987。使用端口映射、SRV 或多个虚拟服务器时，建议显式填写 `server_id`。例如宿主机端口 10087 映射到容器内 9987 时，可从 `serverlist` 查找对应的 `virtualserver_id`。

确认 Query 和机器人连接的是同一虚拟服务器后，用机器人的在线编号查成员关系。

```python
me = (await bot.server_query("clientinfo", {"clid": bot.client_id}))[0]
member_ids = set(me["client_servergroups"].split(","))
groups = await bot.server_query("servergrouplist")
my_groups = [row["name"] for row in groups if row["sgid"] in member_ids]
```

若兑换了默认管理员密钥，`my_groups` 应包含 `Server Admin`。自定义组以服务端的实际组名和编号为准。

## 管理命令示例 {#commands}

`client_command` 和 `server_query` 都接收命令名、参数字典、可选的 `flags` 和 `rows`。只有 `server_query` 支持 `instance=True`。请传原始字符串、整数或布尔值，适配器负责转义并将布尔值转成 1 或 0。

```python
# flags 省略前导短横线
clients = await bot.server_query("clientlist", flags=["uid", "groups"])
channels = await bot.server_query("channellist")
```

返回类型为 `list[dict[str, str]]`。成功但没有数据时返回空列表。字段值都是字符串，需要计算时自行转成数字。客户端命令的响应还取决于底层 tsclient-rs 的支持。

| 编号 | 含义 | 常用来源 |
| --- | --- | --- |
| `clid` | 本次连接的在线客户端编号，重连后可能改变 | `clientlist`、`event.invoker_id` |
| `cldbid` | 该虚拟服务器上的客户端数据库编号 | `clientlist` 的 `client_database_id` |
| `cid` | 频道编号 | `channellist` |
| `sgid` | 服务器组编号 | `servergrouplist` |

以下示例会实际修改服务器状态。请逐项确认目标，并用实际编号替换示例值。

```python
# 将两名在线用户移至频道 2，rows 中每个字典对应一名用户
await bot.server_query("clientmove", {"cid": 2}, rows=[{"clid": 7}, {"clid": 8}])

# 将数据库编号 42 的用户加入服务器组 10
await bot.server_query("servergroupaddclient", {"sgid": 10, "cldbid": 42})

# 在目标虚拟服务器发送公告
await bot.server_query("sendtextmessage", {"targetmode": 3, "target": 1, "msg": "即将维护"})
```

### 为服务器组生成一次性密钥

先从 `servergrouplist` 核对目标组编号和权限。下例为服务器组 10 创建密钥。只通过可信渠道交付密钥，避免打印返回值或将其发到频道。

```python
created = await bot.server_query("privilegekeyadd", {"tokentype": 0, "tokenid1": 10, "tokenid2": 0})
token = created[0]["token"]
```

## 连接与排错

每次 Query 调用都会独立登录，结束后关闭连接。选服和订阅不会跨调用保留。同一 Bot 的请求串行执行，两次建连至少间隔 1 秒，排队时间不计入 `timeout`。多个 Bot 共享出口时仍可能触发限流。

| 现象 | 检查方法 |
| --- | --- |
| 配置提示未知字段 | 确认已升级到 `0.2.0` 或更高版本，检查字段是否放在对应客户端对象中 |
| 登录成功但无管理员权限 | 核对身份文件、密钥所属服务器和组成员关系。已消费的密钥无法重复使用 |
| `ActionFailed` | 检查 Query 配置、密码、命令权限和错误码。若失败命令为 `use`，先核对选服参数 |
| 错误 `524` | 降低请求频率，检查是否有其他插件或客户端共享同一出口 |
| `NetworkError` | 检查 Bot 是否断线、Query 端口是否可达、主机公钥是否匹配以及是否超时。写操作超时后先查询实际状态，再决定是否重试 |

接入聊天指令前，请参考[按 UID 限制管理命令](api.md#authorize)。不要将用户输入直接转发为命令、参数名或身份凭据。
