import asyncio
from typing import Literal, Protocol, cast, override

import anyio
from nonebot.drivers import Driver
from nonebot.exception import ActionFailed, ApiNotAvailable, NetworkError
from nonebot.utils import escape_tag, logger_wrapper
from pydantic import SecretStr

from nonebot import get_plugin_config, require
from nonebot.adapters import Adapter as BaseAdapter
from nonebot.adapters import Bot as BaseBot

from . import _native, query
from .bot import Bot, Channel, ChannelClient
from .config import ClientConfig, Config, load_identity
from .event import MessageEvent, make_event
from .types import QueryArgs, Rows


class _Logger(Protocol):
    def __call__(self, level: str, message: str, exception: Exception | None = None) -> None: ...


log: _Logger = cast(_Logger, logger_wrapper("TeamSpeak"))


def _secret(value: SecretStr | None) -> str | None:
    return value.get_secret_value() if value is not None and len(value) else None


class Adapter(BaseAdapter):
    @override
    def __init__(self, driver: Driver, **kwargs: object) -> None:
        super().__init__(driver, **kwargs)
        self.teamspeak_config: Config = get_plugin_config(Config)
        self._clients = {c.self_id: c for c in self.teamspeak_config.teamspeak_clients}
        if any(c.identity is None and c.identity_file is None for c in self._clients.values()):
            require("nonebot_plugin_localstore")
        self.on_ready(self._start)

    @classmethod
    @override
    def get_name(cls) -> Literal["TeamSpeak"]:
        return "TeamSpeak"

    async def _start(self) -> None:
        for config in self._clients.values():
            self.driver.task_group.start_soon(self._run, config, name=f"teamspeak:{config.self_id}")

    async def _run(self, config: ClientConfig) -> None:
        try:
            identity = await asyncio.to_thread(load_identity, config, _native.generate_identity)
        except (OSError, ValueError, RuntimeError) as exc:
            log("ERROR", f"{config.self_id} 无法读取或创建身份文件，{escape_tag(str(exc))}")
            return

        delay = config.reconnect_interval
        token = config.server_token
        while True:
            try:
                async with asyncio.timeout(config.connect_timeout):
                    session = await _native.connect(
                        identity=identity,
                        address=await config.connect_address(),
                        nickname=config.nickname,
                        server_token=_secret(token),
                        server_password=_secret(config.server_password),
                        channel_id=config.channel_id,
                        channel_password=_secret(config.channel_password),
                    )
                token = None  # One-shot client_default_token for this identity.
                delay = config.reconnect_interval
                try:
                    await self._listen(config, session)
                finally:
                    try:
                        with anyio.fail_after(5, shield=True):
                            await session.close()
                    except Exception as exc:
                        # A close failure must not replace cancellation during shutdown.
                        log("WARNING", f"{config.self_id} 断开失败，{escape_tag(str(exc))}")
            except ValueError as exc:
                log("ERROR", f"{config.self_id} 配置或身份无效，{escape_tag(str(exc))}")
                return
            except Exception as exc:
                log(
                    "WARNING",
                    f"{config.self_id} 连接中断 ({escape_tag(repr(exc))})，{delay:g} 秒后重试",
                )
            await asyncio.sleep(delay)
            delay = min(delay * 2, max(60, config.reconnect_interval))

    async def _listen(self, config: ClientConfig, session: _native.Session) -> None:
        bot = Bot(self, config.self_id, session)
        slots = asyncio.Semaphore(64)

        async def dispatch(event: MessageEvent) -> None:
            try:
                await bot.handle_event(event)
            except Exception as exc:
                log("ERROR", f"{bot.self_id} 事件处理失败，{escape_tag(repr(exc))}")
            finally:
                slots.release()

        async with anyio.create_task_group() as events:
            self.bot_connect(bot)
            try:
                version = escape_tag(bot.server_version or "unknown")
                log(
                    "INFO",
                    f"{bot.self_id} 已连接 TeamSpeak Server {version}，当前频道 {bot.channel_id}",
                )
                while True:
                    payload = await session.recv()
                    try:
                        event = make_event(
                            *payload,
                            self_id=bot.self_id,
                            client_id=bot.client_id,
                            pinned_channel=config.channel_id,
                            nicknames={bot.nickname, *self.config.nickname},
                        )
                    except (TypeError, ValueError) as exc:
                        log("WARNING", f"{bot.self_id} 跳过无法解析的事件（{type(exc).__name__}）")
                        continue
                    if event is None:
                        continue
                    await slots.acquire()
                    events.start_soon(dispatch, event)
            finally:
                self.bot_disconnect(bot)

    async def _server_query(self, bot: Bot, command: str, instance: bool) -> Rows:
        # Serialise fresh logins and recheck the connection after waiting.
        async with bot._query_lock:
            loop = asyncio.get_running_loop()
            await asyncio.sleep(max(0, bot._next_query - loop.time()))
            if self.bots.get(bot.self_id) is not bot:
                raise NetworkError(self.get_name(), "TeamSpeak session disconnected")
            bot._next_query = loop.time() + 1
            return await query.execute(self._clients[bot.self_id], command, instance)

    @override
    async def _call_api(
        self, bot: BaseBot, api: str, **data: object
    ) -> list[Channel] | list[ChannelClient] | Rows | None:
        if not isinstance(bot, Bot) or self.bots.get(bot.self_id) is not bot:
            raise NetworkError(self.get_name(), "TeamSpeak session disconnected")
        log("DEBUG", f"{bot.self_id} 调用 API {escape_tag(api)}")
        session = bot._session
        if api == "get_channel_list":
            return [Channel(*row) for row in session.channels()]
        if api == "get_channel_clients":
            return [ChannelClient(*row) for row in session.channel_clients()]
        try:
            if api in {"server_query", "client_command"}:
                # NoneBot forwards the keyword arguments through untyped API hooks.
                args = cast(QueryArgs, data)
                command = query.encode(
                    args["command"],
                    args.get("params") or {},
                    args.get("flags", ()),
                    args.get("rows", ()),
                )
                if api == "server_query":
                    return await self._server_query(bot, command, args.get("instance", False))
                return await session.command(command)

            if api not in {"send_private_message", "send_channel_message"}:
                raise ApiNotAvailable(self.get_name(), api)
            text = str(data["message"])
            if not text or "\x00" in text:
                raise ValueError("TeamSpeak messages must be non-empty and contain no NUL")
            if api == "send_private_message":
                client_id = data["client_id"]
                if not isinstance(client_id, int) or not 1 <= client_id <= 65535:
                    raise ValueError("Invalid TeamSpeak client ID")
                uid = data.get("uid")
                if uid is not None and not isinstance(uid, str):
                    raise TypeError("Expected a TeamSpeak UID string")
                await session.send_private(client_id, text, uid)
                return None

            channel_id = bot.channel_id
            expected = data.get("channel_id")
            if expected is not None and expected != channel_id:
                raise ActionFailed(self.get_name(), "Cannot send outside the current channel")
            await session.send_channel(channel_id, text)
            return None
        except OSError as exc:
            message = "TeamSpeak command failed" if api == "client_command" else str(exc)
            raise NetworkError(self.get_name(), message) from exc
        except RuntimeError as exc:
            raise ActionFailed(self.get_name(), str(exc)) from exc
