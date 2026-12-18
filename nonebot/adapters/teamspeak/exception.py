"""TeamSpeak 适配器异常。"""

from typing import override

from nonebot.exception import ActionFailed as BaseActionFailed
from nonebot.exception import AdapterException
from nonebot.exception import ApiNotAvailable as BaseApiNotAvailable
from nonebot.exception import NetworkError as BaseNetworkError


class TeamSpeakAdapterException(AdapterException):
    """TeamSpeak 适配器异常基类。"""

    def __init__(self, *args: object) -> None:
        super().__init__("TeamSpeak", *args)


class NetworkError(BaseNetworkError, TeamSpeakAdapterException):
    """TeamSpeak 网络或连接错误。"""

    def __init__(self, msg: str | None = None) -> None:
        super().__init__(msg)
        self.msg: str | None = msg

    @override
    def __repr__(self) -> str:
        return f"NetworkError(message={self.msg!r})"


class ActionFailed(BaseActionFailed, TeamSpeakAdapterException):
    """TeamSpeak 服务端拒绝操作或命令执行失败。"""

    def __init__(
        self,
        msg: str | None = None,
        *,
        code: int | None = None,
        command: str | None = None,
    ) -> None:
        super().__init__(msg)
        self.msg: str | None = msg
        self.code: int | None = code
        self.command: str | None = command

    @override
    def __repr__(self) -> str:
        details = [f"message={self.msg!r}"]
        if self.command is not None:
            details.append(f"command={self.command!r}")
        if self.code is not None:
            details.append(f"code={self.code}")
        return f"ActionFailed({', '.join(details)})"


class ApiNotAvailable(BaseApiNotAvailable, TeamSpeakAdapterException):
    """调用了 TeamSpeak 适配器不支持的 API。"""

    def __init__(self, api: str | None = None) -> None:
        super().__init__(api)
        self.api: str | None = api

    @override
    def __repr__(self) -> str:
        return f"ApiNotAvailable(api={self.api!r})"
