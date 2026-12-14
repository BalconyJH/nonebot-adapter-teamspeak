<p align="center">
  <img src="docs/assets/mark.svg" width="180" height="180" alt="NoneBot × TeamSpeak">
</p>

<div align="center">

# NoneBot-Adapter-TeamSpeak

_✨ 让 NoneBot2 加入你的 TeamSpeak 频道 ✨_

[快速开始](https://github.com/BalconyJH/nonebot-adapter-teamspeak/blob/main/docs/index.md) · [配置与 Docker 部署](https://github.com/BalconyJH/nonebot-adapter-teamspeak/blob/main/docs/configuration.md) · [插件开发](https://github.com/BalconyJH/nonebot-adapter-teamspeak/blob/main/docs/api.md)

</div>

这个适配器让 NoneBot2 以普通客户端身份连接 TeamSpeak 3 或 6，无需安装 TeamSpeak 桌面客户端，也无需 ServerQuery 账号。

## 支持矩阵

| 功能 | TeamSpeak 3 | TeamSpeak 6 | 说明 |
| --- | :---: | :---: | --- |
| 频道文字 | ✅ | ✅ | 在当前频道收发消息 |
| 私聊 | ✅ | ✅ | 与在线用户收发文字消息 |
| 频道查询 | ✅ | ✅ | 获取频道列表和当前频道的可见成员 |
| 身份保存 | ✅ | ✅ | 首次登录时生成身份，重启后复用 |
| 断线重连 | ✅ | ✅ | 连接中断后自动重试 |
| 多客户端 | ✅ | ✅ | 同一个 NoneBot 实例可连接多个频道，每个客户端同时加入一个频道 |
| 语音通话 | ❌ | ❌ | |
| 全服广播 | ❌ | ❌ | |

## 安装

需要 Python 3.12+。安装适合当前平台的预编译 Wheel 时无需 Rust。

包发布到 PyPI 后，在已有的 NoneBot 项目中任选一种方式安装：

```sh
uv add nonebot-adapter-teamspeak
# 或
python -m pip install nonebot-adapter-teamspeak
```

首次发布前，可以从 [GitHub Actions](https://github.com/BalconyJH/nonebot-adapter-teamspeak/actions/workflows/ci.yml) 下载对应平台的 Wheel，见[安装步骤](https://github.com/BalconyJH/nonebot-adapter-teamspeak/blob/main/docs/index.md#安装本地-wheel)。

## 接入 NoneBot

在 `nonebot.init()` 之后、`nonebot.run()` 之前注册适配器：

```python
import nonebot
from nonebot.adapters.teamspeak import Adapter

nonebot.get_driver().register_adapter(Adapter)
```

在项目的 `.env` 中添加客户端配置，把 `address` 换成服务器地址和 UDP 端口：

```dotenv
TEAMSPEAK_CLIENTS=[{"self_id":"demo","address":"127.0.0.1:9987","nickname":"NoneBot"}]
```

重启后，频道成员列表里会出现 `NoneBot`。试试[写一个回复命令](https://github.com/BalconyJH/nonebot-adapter-teamspeak/blob/main/docs/api.md)，让它在频道和私聊中回应 `/hello`。

## 致谢

- [NoneBot2](https://github.com/nonebot/nonebot2) 提供了机器人框架和适配器接口。项目图标的设计参考了 [Adapter-QQ](https://github.com/nonebot/adapter-qq)。
- [tsclient-rs](https://github.com/Dr1mH4X/tsclient-rs) 实现了 TeamSpeak 客户端协议，也感谢它的上游项目 [teamspeak-js](https://github.com/honeybbq/teamspeak-js)。
- [PyO3](https://github.com/PyO3/pyo3) 让我们能在 Python 中调用 Rust 客户端。

## 许可证

本项目采用 [GNU Affero General Public License v3.0（AGPL-3.0）](LICENSE) 开源。
