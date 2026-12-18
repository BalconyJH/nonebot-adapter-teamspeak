"""TeamSpeak 适配器内部工具。"""

from typing import Protocol, cast

from nonebot.utils import logger_wrapper


class _Logger(Protocol):
    def __call__(self, level: str, message: str, exception: Exception | None = None) -> None: ...


log: _Logger = cast(_Logger, logger_wrapper("TeamSpeak"))
