"""Type-check public plugin usage without connecting to a server."""

from datetime import datetime
from typing import TYPE_CHECKING, Literal, assert_type, get_overloads, get_type_hints

from nonebot.adapters.teamspeak import (
    Adapter,
    Bot,
    Channel,
    ChannelClient,
    ChannelMessageEvent,
    Content,
    Message,
    MessageSegment,
    Params,
    PrivateMessageEvent,
    Rows,
    Text,
    _native,
)
from nonebot.adapters.teamspeak.types import QueryArgs


def test_call_api_signatures() -> None:
    hints = get_type_hints(Bot.__init__, localns={"Adapter": Adapter})
    assert hints["adapter"] is Adapter
    assert hints["session"] is _native.Session
    assert get_overloads(Bot.call_api)
    assert QueryArgs.__required_keys__ == {"command"}
    assert QueryArgs.__optional_keys__ == {"params", "rows", "flags", "instance"}


if TYPE_CHECKING:

    async def plugin_calls(
        bot: Bot,
        event: ChannelMessageEvent | PrivateMessageEvent,
        message: Content,
        api: str,
    ) -> None:
        assert_type(Adapter.get_name(), Literal["TeamSpeak"])
        assert_type(bot.adapter, Adapter)
        assert_type(bot.client_id, int)
        assert_type(bot.uid, str)
        assert_type(bot.server_version, str)
        assert_type(event.time, datetime)
        assert_type(event.message_id, str)
        assert_type(event.reply, None)
        assert_type(MessageSegment.text("hello"), Text)
        assert_type(event.get_type(), Literal["message"])
        assert_type(event.get_message(), Message)
        assert_type(event.original_message[0], MessageSegment)
        if isinstance(event, PrivateMessageEvent):
            assert_type(event.get_event_name(), Literal["private_message"])
        else:
            assert_type(event.get_event_name(), Literal["channel_message"])
        assert_type(await bot.send(event, "hello", at_sender=True), None)
        assert_type(await bot.send_channel_message(message), None)
        assert_type(await bot.send_private_message(1, message, uid="peer"), None)
        assert_type(await bot.get_channel_list(), list[Channel])
        assert_type(await bot.get_channel_clients(), list[ChannelClient])
        assert_type(await bot.call_api("get_channel_list"), list[Channel])
        assert_type(await bot.call_api("get_channel_clients"), list[ChannelClient])
        assert_type(await bot.call_api("send_channel_message", message=message), None)
        assert_type(await bot.call_api("send_private_message", client_id=1, message=message), None)
        params: Params = {"cid": 1, "name": "Lobby", "force": False}
        args: QueryArgs = {"command": "serverlist", "instance": True}
        assert_type(await bot.call_api("client_command", command="clientmove", params=params), Rows)
        assert_type(await bot.call_api("server_query", **args), Rows)
        assert_type(await bot.client_command("clientlist", flags=["uid"]), Rows)
        assert_type(await bot.server_query("serverlist", instance=True), Rows)
        assert_type(await bot.call_api(api), object)

    async def native_calls(session: _native.Session) -> None:
        assert_type(session.channels(), list[tuple[int, int, str]])
        assert_type(session.channel_clients(), list[tuple[int, str, str | None]])
        assert_type(await session.recv(), tuple[int, int, int, str, str, str])
        assert_type(await session.command("clientlist"), Rows)
        assert_type(await session.close(), None)
