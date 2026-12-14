# NoneBot TeamSpeak 适配器

在 NoneBot2 项目中接入 TeamSpeak 3 或 6。机器人以普通客户端身份加入频道，可以收发频道文字和私聊，无需 ServerQuery 账号或桌面客户端。

## 安装

需要 Python 3.12+。包发布至 PyPI 后，使用 `uv add nonebot-adapter-teamspeak` 或 `python -m pip install nonebot-adapter-teamspeak` 安装。匹配平台的 Wheel 已包含原生扩展，无需本地编译。

预编译 Wheel 覆盖 Linux（x86_64、ARM64）、Windows（x64）和 macOS（仅 Apple Silicon）。

### 安装本地 Wheel

1. 打开 [GitHub Actions](https://github.com/BalconyJH/nonebot-adapter-teamspeak/actions/workflows/ci.yml)，选择 `main` 分支有成功构建记录的一次运行。
2. 在 Artifacts 中下载与系统和处理器匹配的 `dist-*` 压缩包，例如 Apple Silicon 对应 `dist-macosx_arm64`。解压出 `.whl` 文件。
3. 在机器人项目中运行以下命令之一，按实际下载位置和文件名修改路径。

```sh
uv add ./nonebot_adapter_teamspeak-0.1.0-cp312-abi3-macosx_11_0_arm64.whl
# 或
python -m pip install ./nonebot_adapter_teamspeak-0.1.0-cp312-abi3-macosx_11_0_arm64.whl
```

## 注册和配置

在 `nonebot.init()` 之后、`nonebot.run()` 之前注册适配器。

```python
import nonebot
from nonebot.adapters.teamspeak import Adapter

nonebot.get_driver().register_adapter(Adapter)
```

保留项目原有的驱动，在 `.env` 中添加以下配置。将地址改为你的服务器地址和 UDP 端口。

```dotenv
TEAMSPEAK_CLIENTS=[{"self_id":"demo","address":"127.0.0.1:9987","nickname":"NoneBot"}]
```

重启后确认 `NoneBot` 已加入频道，再[编写第一个命令插件](api.md)。指定频道、设置密码或通过 Docker 服务名连接，见[配置与兼容性](configuration.md)。

## 从源码运行示例

只有从源码编译原生扩展时才需要 [Rust](https://rustup.rs/)。要运行仓库自带的示例，安装稳定版 Rust 和 [uv](https://docs.astral.sh/uv/)，在仓库根目录将 `.env.example` 复制为 `.env` 并修改服务器地址。已有配置时请保留原文件。

```sh
uv run --locked python examples/bot.py
```

在同一频道发送 `@NoneBot /ping` 或私聊发送 `/ping`，示例机器人会回复 `pong`。
