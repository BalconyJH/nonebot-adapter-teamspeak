import asyncio
from typing import Any, override

from nonebot.drivers import Driver
from nonebot.exception import ActionFailed, ApiNotAvailable, NetworkError
from nonebot.utils import escape_tag, logger_wrapper

from nonebot import get_plugin_config, require
from nonebot.adapters import Adapter as BaseAdapter
from nonebot.adapters import Bot as BaseBot

from . import _native, query
from .bot import Bot, Channel, ChannelClient
from .config import ClientConfig, Config, load_identity
from .event import make_event

log = logger_wrapper("TeamSpeak")


class Adapter(BaseAdapter):
    @override
    def __init__(self, driver: Driver, **kwargs: Any) -> None:
        super().__init__(driver, **kwargs)
        self.teamspeak_config = get_plugin_config(Config)
        if any(
            client.identity is None and client.identity_file is None
            for client in self.teamspeak_config.teamspeak_clients
        ):
            require("nonebot_plugin_localstore")
        self._tasks: list[asyncio.Task[None]] = []
        self.on_ready(self._start)
        self.driver.on_shutdown(self._stop)

    @classmethod
    @override
    def get_name(cls) -> str:
        return "TeamSpeak"

    async def _start(self) -> None:
        for config in self.teamspeak_config.teamspeak_clients:
            self._tasks.append(
                asyncio.create_task(self._run(config), name=f"teamspeak:{config.self_id}")
            )

    async def _stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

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
                        identity=identity.strip(),
                        address=await config.connect_address(),
                        nickname=config.nickname,
                        server_token=token.get_secret_value() if token else None,
                        server_password=config.server_password.get_secret_value()
                        if config.server_password
                        else None,
                        channel_id=config.channel_id,
                        channel_password=config.channel_password.get_secret_value()
                        if config.channel_password
                        else None,
                    )
                token = None  # One-shot client_default_token for this identity.
                delay = config.reconnect_interval
                try:
                    await self._listen(config, session)
                finally:
                    try:
                        async with asyncio.timeout(5):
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
        pending: set[asyncio.Task[None]] = set()

        def finished(task: asyncio.Task[None]) -> None:
            pending.discard(task)
            if not task.cancelled() and (error := task.exception()) is not None:
                log("ERROR", f"{bot.self_id} 事件处理失败，{escape_tag(repr(error))}")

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
                    channel, mode, sender, uid, name, text = payload
                    if mode == 2 and config.channel_id is not None and channel != config.channel_id:
                        continue
                    event = make_event(
                        self_id=bot.self_id,
                        client_id=bot.client_id,
                        channel_id=channel,
                        target_mode=mode,
                        invoker_id=sender,
                        invoker_uid=uid,
                        invoker_name=name,
                        text=text,
                        nicknames={bot.nickname, *self.config.nickname},
                    )
                except (TypeError, ValueError) as exc:
                    log("WARNING", f"{bot.self_id} 跳过无法解析的事件（{type(exc).__name__}）")
                    continue
                if event is None:
                    continue
                if len(pending) >= 64:
                    await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                task = asyncio.create_task(bot.handle_event(event))
                pending.add(task)
                task.add_done_callback(finished)
        finally:
            self.bot_disconnect(bot)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)

    @override
    async def _call_api(self, bot: BaseBot, api: str, **data: Any) -> Any:
        if not isinstance(bot, Bot) or self.bots.get(bot.self_id) is not bot:
            raise NetworkError(self.get_name(), "TeamSpeak session disconnected")
        log("DEBUG", f"{bot.self_id} 调用 API {escape_tag(api)}")
        session = bot._session
        if api == "get_channel_list":
            return [Channel(*row) for row in session.channels()]
        if api == "get_channel_clients":
            return [ChannelClient(*row) for row in session.channel_clients()]
        if api in {"server_query", "client_command"}:
            command = query.encode(
                data["command"],
                data.get("params") or {},
                data.get("flags", ()),
                data.get("rows", ()),
            )
            if api == "server_query":
                config = next(
                    c for c in self.teamspeak_config.teamspeak_clients if c.self_id == bot.self_id
                )
                # A fresh login and "use" count towards the server's flood limit.
                async with bot._query_lock:
                    loop = asyncio.get_running_loop()
                    if bot._next_query > loop.time():
                        await asyncio.sleep(bot._next_query - loop.time())
                    if self.bots.get(bot.self_id) is not bot:
                        raise NetworkError(self.get_name(), "TeamSpeak session disconnected")
                    bot._next_query = loop.time() + 1.0
                    return await query.execute(config, command, data.get("instance", False))
            try:
                return await session.command(command)
            except OSError as exc:
                raise NetworkError(self.get_name(), "TeamSpeak command failed") from exc
            except RuntimeError as exc:
                raise ActionFailed(self.get_name(), str(exc)) from exc
        if api not in {"send_private_message", "send_channel_message"}:
            raise ApiNotAvailable(self.get_name(), api)

        text = str(data["message"])
        if not text or "\x00" in text:
            raise ValueError("TeamSpeak messages must be non-empty and contain no NUL")
        try:
            if api == "send_private_message":
                client_id = data["client_id"]
                if not isinstance(client_id, int) or not 1 <= client_id <= 65535:
                    raise ValueError("Invalid TeamSpeak client ID")
                await session.send_private(client_id, text, data.get("uid"))
            else:
                channel_id = data.get("channel_id")
                if channel_id is None:
                    channel_id = bot.channel_id
                if channel_id != bot.channel_id:
                    raise ActionFailed(self.get_name(), "Cannot send outside the current channel")
                await session.send_channel(channel_id, text)
        except OSError as exc:
            raise NetworkError(self.get_name(), str(exc)) from exc
        except RuntimeError as exc:
            raise ActionFailed(self.get_name(), str(exc)) from exc
