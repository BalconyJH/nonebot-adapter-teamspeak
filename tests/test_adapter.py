import asyncio
from collections.abc import AsyncIterator
from typing import override

from nonebot.config import Config as NoneBotConfig
from nonebot.config import Env
from nonebot.drivers.none import Driver
from nonebot.exception import ActionFailed, ApiNotAvailable, NetworkError
from nonebug import App
from pydantic import SecretStr
import pytest
import pytest_asyncio
from pytest_mock import MockerFixture, MockType

from nonebot.adapters.teamspeak import (
    ActionFailed as TSActionFailed,
)
from nonebot.adapters.teamspeak import (
    Adapter,
    Bot,
    Channel,
    ChannelClient,
    ClientConfig,
    Config,
    MessageEvent,
    TeamSpeakAdapterException,
    _native,
    query,
)
from nonebot.adapters.teamspeak import (
    ApiNotAvailable as TSApiNotAvailable,
)
from nonebot.adapters.teamspeak import (
    NetworkError as TSNetworkError,
)
from nonebot.adapters.teamspeak import adapter as adapter_module
from nonebot.adapters.teamspeak import bot as bot_module
from nonebot.adapters.teamspeak.event import make_event


@pytest_asyncio.fixture(loop_scope="function")
async def connection(
    mocker: MockerFixture, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[Bot, MockType]]:
    client = ClientConfig(
        self_id="demo", address="localhost", server_token=SecretStr("once"), reconnect_interval=0.01
    )
    config = Config(teamspeak_clients=[client])
    monkeypatch.setattr(adapter_module, "get_plugin_config", mocker.Mock(return_value=config))
    monkeypatch.setattr(adapter_module, "load_identity", mocker.Mock(return_value="identity"))
    driver = Driver(Env(), NoneBotConfig(_env_file=None))
    adapter = Adapter(driver)
    connected: asyncio.Queue[Bot] = asyncio.Queue()
    sessions: list[MockType] = []

    async def connect(**kwargs: object) -> MockType:
        inbox: asyncio.Queue[object] = asyncio.Queue()

        async def receive() -> object:
            payload = await inbox.get()
            if payload is None:
                raise ConnectionError("disconnected")
            return payload

        session = mocker.create_autospec(
            _native.Session,
            instance=True,
            client_id=len(sessions) + 1,
            channel_id=42,
            nickname="Bot",
            server_version="3.13.9",
            uid="bot",
            recv=receive,
            close=mocker.AsyncMock(),
            send_channel=mocker.AsyncMock(),
            send_private=mocker.AsyncMock(),
            inbox=inbox,
            connected=connected,
            token=kwargs["server_token"],
            command=mocker.AsyncMock(return_value=[]),
        )
        sessions.append(session)
        return session

    monkeypatch.setattr(_native, "connect", connect)
    register = adapter.bot_connect

    def on_connect(bot: Bot) -> None:
        register(bot)
        connected.put_nowait(bot)

    monkeypatch.setattr(adapter, "bot_connect", on_connect)
    async with driver._lifespan:
        bot = await asyncio.wait_for(connected.get(), 3)
        assert driver.bots["demo"] is bot
        yield bot, sessions[0]
    assert not adapter.bots and not driver.bots
    for session in sessions:
        session.close.assert_awaited_once()


def test_explicit_identity_skips_localstore(mocker: MockerFixture) -> None:
    client = ClientConfig(self_id="demo", address="localhost", identity=SecretStr("identity"))
    mocker.patch.object(
        adapter_module, "get_plugin_config", return_value=Config(teamspeak_clients=[client])
    )
    require = mocker.patch.object(adapter_module, "require")
    Adapter(Driver(Env(), NoneBotConfig(_env_file=None)))
    require.assert_not_called()


async def test_dispatch_and_reply(
    connection: tuple[Bot, MockType], mocker: MockerFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    bot, session = connection
    events: asyncio.Queue[tuple[Bot, MessageEvent]] = asyncio.Queue()

    async def dispatch(current: Bot, event: MessageEvent) -> None:
        await events.put((current, event))

    monkeypatch.setattr(bot_module, "handle_event", dispatch)
    before, after = mocker.AsyncMock(), mocker.AsyncMock()
    monkeypatch.setattr(Bot, "_calling_api_hook", {before})
    monkeypatch.setattr(Bot, "_called_api_hook", {after})
    session.inbox.put_nowait((42, 2, 9, "peer", None, "invalid"))
    for mode in (2, 1):
        session.inbox.put_nowait((42, mode, 9, "peer", "Alice", "/ping"))
        current, event = await asyncio.wait_for(events.get(), 3)
        assert current is bot and event.get_plaintext() == "/ping"
        await bot.send(event, "pong", at_sender=True)
    session.send_channel.assert_awaited_once_with(42, "@Alice pong")
    session.send_private.assert_awaited_once_with(9, "pong", "peer")
    assert before.await_count == after.await_count == 2


async def test_reject_unroutable_replies(
    connection: tuple[Bot, MockType], monkeypatch: pytest.MonkeyPatch
) -> None:
    class CustomMessageEvent(MessageEvent):
        @override
        def get_session_id(self) -> str:
            return self.self_id

    bot, session = connection
    assert Adapter.get_name() == "TeamSpeak"
    event = make_event(
        42,
        2,
        9,
        "peer",
        "Alice",
        "ping",
        self_id=bot.self_id,
        client_id=bot.client_id,
    )
    assert event is not None
    with pytest.raises(ValueError, match="addressed to this bot"):
        await bot.send(event.model_copy(update={"self_id": "other"}), "pong")
    with pytest.raises(ActionFailed, match="earlier connection"):
        await bot.send(event.model_copy(update={"client_id": 99}), "pong")
    custom = CustomMessageEvent.model_validate(event.model_dump())
    assert custom.get_event_name() == "message"
    handled: list[MessageEvent] = []

    async def record(_: Bot, incoming: MessageEvent) -> None:
        handled.append(incoming)

    monkeypatch.setattr(bot_module, "handle_event", record)
    await bot.handle_event(custom)
    assert handled == [custom] and not custom.is_tome()
    with pytest.raises(ValueError, match="Unknown TeamSpeak message type"):
        await bot.send(custom, "pong")
    session.send_channel.assert_not_awaited()
    session.send_private.assert_not_awaited()


async def test_reconnect(connection: tuple[Bot, MockType]) -> None:
    bot, session = connection
    session.inbox.put_nowait(None)
    current = await asyncio.wait_for(session.connected.get(), 3)
    assert current.client_id != bot.client_id
    assert session.token == "once" and getattr(current._session, "token", "missing") is None
    with pytest.raises(NetworkError):
        await bot.get_channel_list()


async def test_api_errors(connection: tuple[Bot, MockType]) -> None:
    bot, session = connection
    with pytest.raises(ApiNotAvailable):
        await bot.call_api("unknown")
    with pytest.raises(ValueError):
        await bot.send_private_message(0, "hello")
    with pytest.raises(ValueError):
        await bot.send_channel_message("")
    with pytest.raises(ActionFailed):
        await bot.send_channel_message("hello", channel_id=43)
    session.send_channel.assert_not_awaited()
    session.send_channel.side_effect = OSError("closed")
    session.send_private.side_effect = RuntimeError("refused")
    with pytest.raises(NetworkError):
        await bot.send_channel_message("hello")
    with pytest.raises(ActionFailed):
        await bot.send_private_message(9, "hello")


async def test_private_message_api(app: App, mocker: MockerFixture) -> None:
    async with app.test_api() as context:
        adapter = context.create_adapter(base=Adapter)
        bot = context.create_bot(
            base=Bot,
            adapter=adapter,
            self_id="demo",
            session=mocker.Mock(client_id=1, uid="bot", server_version="3.13.9"),
        )
        context.should_call_api(
            "send_private_message",
            {"client_id": 9, "message": "pong", "uid": "peer"},
            adapter=adapter,
        )
        await bot.send_private_message(9, "pong", uid="peer")


async def test_client_admin(connection: tuple[Bot, MockType]) -> None:
    bot, session = connection
    with pytest.raises(ValueError, match="Empty privilege key"):
        await bot.use_privilege_key("  ")
    session.command.assert_not_awaited()
    await bot.use_privilege_key("abc+/=")
    session.command.assert_awaited_once_with(r"privilegekeyuse token=abc+\/=")
    await bot.client_command("clientmove", {"cid": 2}, rows=[{"clid": 3}, {"clid": 4}])
    session.command.assert_awaited_with("clientmove cid=2 clid=3|clid=4")
    with pytest.raises(ActionFailed):
        await bot.server_query("serverlist", instance=True)
    with pytest.raises(ValueError):
        await bot.client_command("clientlist\nserverstop")
    session.command.side_effect = RuntimeError("denied")
    with pytest.raises(ActionFailed):
        await bot.client_command("banlist")


async def test_disconnect_cancels_pending_events(
    connection: tuple[Bot, MockType], monkeypatch: pytest.MonkeyPatch
) -> None:
    bot, session = connection
    started, cancelled = asyncio.Event(), asyncio.Event()

    async def dispatch(current: Bot, event: MessageEvent) -> None:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    monkeypatch.setattr(bot_module, "handle_event", dispatch)
    async with asyncio.timeout(3):
        session.inbox.put_nowait((42, 1, 9, "peer", "Alice", "/wait"))
        await started.wait()
        session.inbox.put_nowait(None)
        await cancelled.wait()
        assert await session.connected.get() is not bot
    session.close.assert_awaited_once()


async def test_queued_query_rechecks_session(
    connection: tuple[Bot, MockType], mocker: MockerFixture
) -> None:
    bot, session = connection
    execute = mocker.patch.object(query, "execute")
    async with asyncio.timeout(3):
        async with bot._query_lock:
            task = asyncio.create_task(bot.server_query("serverlist", instance=True))
            await asyncio.sleep(0)
            session.inbox.put_nowait(None)
            await session.connected.get()
        with pytest.raises(NetworkError):
            await task
    execute.assert_not_called()


async def test_channel_queries_and_invalid_uid(connection: tuple[Bot, MockType]) -> None:
    bot, session = connection
    session.channels.return_value = [(1, 0, "Lobby"), (42, 1, "BotRoom")]
    session.channel_clients.return_value = [(1, "Bot", "bot"), (9, "Alice", "peer")]
    assert await bot.get_channel_list() == [Channel(1, 0, "Lobby"), Channel(42, 1, "BotRoom")]
    assert await bot.get_channel_clients() == [
        ChannelClient(1, "Bot", "bot"),
        ChannelClient(9, "Alice", "peer"),
    ]
    with pytest.raises(TypeError, match="UID"):
        await bot.call_api("send_private_message", client_id=9, message="hi", uid=123)


async def test_event_skip_and_handler_error(
    connection: tuple[Bot, MockType], monkeypatch: pytest.MonkeyPatch
) -> None:
    bot, session = connection
    delivered: asyncio.Queue[str] = asyncio.Queue()

    async def dispatch(_: Bot, event: MessageEvent) -> None:
        text = event.get_plaintext()
        if text == "boom":
            raise RuntimeError("handler failed")
        await delivered.put(text)

    monkeypatch.setattr(bot_module, "handle_event", dispatch)
    # Self message is filtered out by make_event (returns None).
    session.inbox.put_nowait((42, 2, bot.client_id, "bot", "Bot", "self"))
    session.inbox.put_nowait((42, 1, 9, "peer", "Alice", "boom"))
    session.inbox.put_nowait((42, 1, 9, "peer", "Alice", "after"))
    assert await asyncio.wait_for(delivered.get(), 3) == "after"


async def test_close_failure_still_reconnects(connection: tuple[Bot, MockType]) -> None:
    bot, session = connection
    session.close.side_effect = RuntimeError("close failed")
    session.inbox.put_nowait(None)
    reconnected = await asyncio.wait_for(session.connected.get(), 3)
    assert reconnected is not bot


@pytest.mark.parametrize(
    ("text", "expected", "addressed"),
    [
        ("@Bot， /ping", "/ping", True),
        ("Bot: [B]hello[/B]", "[B]hello[/B]", True),
        ("@Bot", "", True),
        ("Botany", "Botany", False),
    ],
)
async def test_handle_event_strips_channel_address(
    connection: tuple[Bot, MockType],
    monkeypatch: pytest.MonkeyPatch,
    text: str,
    expected: str,
    addressed: bool,
) -> None:
    _, session = connection
    seen: asyncio.Queue[MessageEvent] = asyncio.Queue()

    async def dispatch(_: Bot, event: MessageEvent) -> None:
        await seen.put(event)

    monkeypatch.setattr(bot_module, "handle_event", dispatch)
    session.inbox.put_nowait((42, 2, 9, "peer", "Alice", text))
    event = await asyncio.wait_for(seen.get(), 3)
    assert event.get_plaintext() == expected
    assert event.is_tome() is addressed
    assert str(event.original_message) == text


async def test_bot_getattr_and_adapter_exceptions(connection: tuple[Bot, MockType]) -> None:
    bot, _ = connection
    with pytest.raises(NotImplementedError):
        _ = bot.unknown_dynamic_api
    with pytest.raises(AttributeError):
        _ = bot.__nonexistent_dunder__

    with pytest.raises(ApiNotAvailable) as api_err:
        await bot.call_api("unknown")
    assert isinstance(api_err.value, TSApiNotAvailable)
    assert isinstance(api_err.value, TeamSpeakAdapterException)
    assert "unknown" in repr(api_err.value)

    with pytest.raises(ActionFailed) as action_err:
        await bot.send_channel_message("hello", channel_id=43)
    assert isinstance(action_err.value, TSActionFailed)
    assert isinstance(action_err.value, TeamSpeakAdapterException)
    assert "current channel" in repr(action_err.value)

    net_err = TSNetworkError("lost")
    assert isinstance(net_err, NetworkError)
    assert isinstance(net_err, TeamSpeakAdapterException)
    assert "lost" in repr(net_err)
    detailed = TSActionFailed("denied", code=2568, command="serverlist")
    assert "2568" in repr(detailed) and "serverlist" in repr(detailed)


async def test_run_exits_on_identity_or_config_error(
    mocker: MockerFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = ClientConfig(self_id="demo", address="localhost", reconnect_interval=0.01)
    config = Config(teamspeak_clients=[client])
    monkeypatch.setattr(adapter_module, "get_plugin_config", mocker.Mock(return_value=config))
    driver = Driver(Env(), NoneBotConfig(_env_file=None))
    adapter = Adapter(driver)

    connect = mocker.patch.object(_native, "connect", new_callable=mocker.AsyncMock)
    monkeypatch.setattr(
        adapter_module, "load_identity", mocker.Mock(side_effect=OSError("unreadable"))
    )
    await adapter._run(client)
    connect.assert_not_awaited()

    monkeypatch.setattr(adapter_module, "load_identity", mocker.Mock(return_value="identity"))
    connect.side_effect = ValueError("invalid identity")
    await adapter._run(client)
    connect.assert_awaited_once()
