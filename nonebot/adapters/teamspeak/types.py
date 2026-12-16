"""TeamSpeak 消息、命令和原生连接共用的类型。"""

from collections.abc import Mapping, Sequence
from typing import NotRequired
from typing_extensions import TypedDict

from .message import Message, MessageSegment

type Content = str | Message | MessageSegment
type Params = Mapping[str, str | int | bool]
type Rows = list[dict[str, str]]


class CommandArgs(TypedDict):
    """客户端命令和 ServerQuery 共用的参数。"""

    command: str
    params: NotRequired[Params | None]
    flags: NotRequired[Sequence[str]]
    rows: NotRequired[Sequence[Params]]


class QueryArgs(CommandArgs):
    instance: NotRequired[bool]


class ChannelMessageArgs(TypedDict):
    message: Content
    channel_id: NotRequired[int | None]


class PrivateMessageArgs(TypedDict):
    client_id: int
    message: Content
    uid: NotRequired[str | None]


class ConnectionOptions(TypedDict, closed=True):
    """原生连接中与客户端身份无关的服务器设置。"""

    address: str
    server_password: NotRequired[str | None]
    channel_id: NotRequired[int | None]
    channel_password: NotRequired[str | None]
    server_token: NotRequired[str | None]
