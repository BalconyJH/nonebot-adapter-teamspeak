"""Opt-in integration test. Run on a dedicated empty test channel only."""

import asyncio
import base64
import os
from pathlib import Path

from nonebot.matcher import Matcher
import pytest

import nonebot
from nonebot.adapters.teamspeak import Adapter, Bot, MessageEvent, _native
from nonebot.adapters.teamspeak.types import ConnectionOptions


@pytest.mark.skipif(
    not os.getenv("TS_TEST_ADDRESS", ""), reason="needs an isolated TeamSpeak server"
)
async def test_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    address = os.environ["TS_TEST_ADDRESS"]
    channel_id = int(os.environ["TS_TEST_CHANNEL"])
    settings: ConnectionOptions = {
        "address": address,
        "channel_id": channel_id,
        "server_password": os.getenv("TS_TEST_PASSWORD"),
        "channel_password": os.getenv("TS_TEST_CHANNEL_PASSWORD"),
    }
    driver = nonebot.get_driver()
    monkeypatch.setattr(
        driver.config,
        "teamspeak_clients",
        [
            {
                **settings,
                "self_id": "nb-check",
                "nickname": "NB-Check",
                "identity_file": str(tmp_path / "test.identity"),
            }
        ],
        raising=False,
    )
    driver.register_adapter(Adapter)
    ping = nonebot.on_command("ping", block=True)
    seen: list[MessageEvent] = []
    connected = asyncio.Event()

    @driver.on_bot_connect
    async def ready(bot: Bot) -> None:
        if bot.self_id == "nb-check":
            connected.set()

    @ping.handle()
    async def reply(matcher: Matcher, event: MessageEvent) -> None:
        seen.append(event)
        await matcher.finish("pong 你好 | / \\ [b]ok[/b]")

    async with asyncio.timeout(40), driver._lifespan:
        await connected.wait()
        bot = driver.bots["nb-check"]
        assert isinstance(bot, Bot)
        version = bot.server_version.split(" ", 1)[0]
        if expected := os.getenv("TS_TEST_VERSION", ""):
            assert version == expected
        assert version
        uid_bytes = {"3": 20, "6": 32}.get(version.split(".", 1)[0])
        if uid_bytes is not None:
            assert len(base64.b64decode(bot.uid, validate=True)) == uid_bytes
        assert bot.channel_id == channel_id
        assert channel_id in {ch.channel_id for ch in await bot.get_channel_list()}
        peer = await _native.connect(
            identity=_native.generate_identity(8), nickname="NB-TestPeer", **settings
        )
        try:
            assert peer.server_version == bot.server_version
            await asyncio.sleep(0.5)
            for mode in (1, 2):
                members = {c.client_id for c in await bot.get_channel_clients()}
                assert members == {bot.client_id, peer.client_id}, "Test channel is not isolated"
                if mode == 1:
                    await peer.send_private(bot.client_id, "/ping", bot.uid)
                else:
                    await peer.send_channel(channel_id, "@NB-Check /ping")
                async with asyncio.timeout(6):
                    while True:
                        channel, target, sender, uid, _, text = await peer.recv()
                        if sender == bot.client_id:
                            assert channel == channel_id
                            assert target == mode
                            assert uid == bot.uid
                            assert text == "pong 你好 | / \\ [b]ok[/b]"
                            break
            assert [e.target_mode for e in seen] == [1, 2]
            assert all(e.is_tome() and e.get_user_id() == peer.uid for e in seen)
        finally:
            await peer.close()
    assert "nb-check" not in driver.bots


@pytest.mark.skipif(
    not all(os.getenv(k) for k in ("TS_TEST_ADDRESS", "TS_TEST_TOKEN", "TS_TEST_QUERY")),
    reason="needs a fresh isolated server, initial privilege key and Query credentials",
)
async def test_admin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Consume the initial Server Admin key on a disposable server."""
    import json

    from nonebot.config import Config as NoneBotConfig
    from nonebot.config import Env
    from nonebot.drivers.none import Driver

    from nonebot.adapters.teamspeak import ClientConfig, Config
    from nonebot.adapters.teamspeak import adapter as adapter_module

    client = ClientConfig.model_validate(
        {
            "self_id": "admin-test",
            "address": os.environ["TS_TEST_ADDRESS"],
            "identity_file": tmp_path / "admin.identity",
            "server_token": os.environ["TS_TEST_TOKEN"],
            "server_query": json.loads(os.environ["TS_TEST_QUERY"]),
        }
    )

    def config(_: type[Config]) -> Config:
        return Config(teamspeak_clients=[client])

    monkeypatch.setattr(adapter_module, "get_plugin_config", config)
    driver = Driver(Env(), NoneBotConfig(_env_file=None))
    adapter = Adapter(driver)
    connected = asyncio.Event()

    @driver.on_bot_connect
    async def ready(bot: Bot) -> None:
        if bot.self_id == client.self_id:
            connected.set()

    async with asyncio.timeout(45), driver._lifespan:
        await connected.wait()
        bot = adapter.bots[client.self_id]
        assert isinstance(bot, Bot)
        servers = await bot.server_query("serverlist", instance=True)
        info = (await bot.server_query("serverinfo"))[0]
        assert any(row["virtualserver_id"] == info["virtualserver_id"] for row in servers)
        me = (await bot.server_query("clientinfo", {"clid": bot.client_id}))[0]
        groups = await bot.server_query("servergrouplist")
        assert any(
            row["name"] == "Server Admin" and row["sgid"] in me["client_servergroups"].split(",")
            for row in groups
        )
        assert await bot.client_command("servergrouplist")

        name = f"NB Test {os.urandom(4).hex()}"
        created = await bot.server_query("servergroupadd", {"name": name, "type": 1})
        sgid = created[0]["sgid"]
        try:
            groups = await bot.server_query("servergrouplist")
            assert any(row["sgid"] == sgid and row["name"] == name for row in groups)
        finally:
            await bot.server_query("servergroupdel", {"sgid": sgid, "force": False})
        assert all(row["sgid"] != sgid for row in await bot.server_query("servergrouplist"))
