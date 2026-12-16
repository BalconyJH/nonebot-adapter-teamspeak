"""TeamSpeak command encoding and isolated ServerQuery sessions."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from pathlib import Path
import re
from urllib.parse import urlsplit

import asyncssh
from nonebot.exception import ActionFailed, NetworkError

from .config import ClientConfig

type Params = Mapping[str, str | int | bool]
type Rows = list[dict[str, str]]

_ESCAPE = dict(zip("\\/ |\a\b\f\n\r\t\v", "\\/spabfnrtv", strict=True))
_UNESCAPE = {v: k for k, v in _ESCAPE.items()}
_TABLE = str.maketrans({k: "\\" + v for k, v in _ESCAPE.items()})


def _fields(params: Params) -> str:
    parts: list[str] = []
    for key, value in params.items():
        if not re.fullmatch("[a-zA-Z0-9_]+", key) or key.lower() == "return_code":
            raise ValueError("Invalid TeamSpeak parameter")
        text = str(int(value) if isinstance(value, bool) else value)
        if "\0" in text:
            raise ValueError("NUL in TeamSpeak parameter")
        parts.append(f"{key}={text.translate(_TABLE)}")
    return " ".join(parts)


def encode(
    command: str, params: Params, flags: Sequence[str] = (), rows: Sequence[Params] = ()
) -> str:
    if not re.fullmatch("[a-z][a-z0-9_]*", command):
        raise ValueError("Invalid TeamSpeak command")
    if isinstance(flags, str) or any(not re.fullmatch("[a-zA-Z0-9_]+", f) for f in flags):
        raise ValueError("Invalid TeamSpeak flag")
    args = [command, *("-" + f for f in flags)]
    if params:
        args.append(_fields(params))
    if rows:
        args.append("|".join(map(_fields, rows)))
    return " ".join(args)


def _parse(row: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for part in row.split(" "):
        key, _, value = part.partition("=")
        if key:
            fields[key] = re.sub(r"\\(.)", lambda m: _UNESCAPE.get(m[1], m[0]), value)
    return fields


async def _exchange(
    write: Callable[[bytes], object],
    readline: Callable[[], Awaitable[bytes]],
    commands: list[str],
) -> Rows:
    async def read() -> str:
        data = await readline()
        if not data:
            raise ConnectionError
        return data.decode().strip("\r\n")

    if await read() not in {"TS3", "TS6"}:
        raise ConnectionError
    await read()  # Welcome banner
    result: Rows = []
    for cmd in commands:
        result = []
        write((cmd + "\n").encode())
        while True:
            line = await read()
            if line.startswith("error "):
                status = _parse(line)
                code = status.get("id", "")
                if not code.isdecimal():
                    raise ConnectionError
                if code != "0":
                    raise ActionFailed("TeamSpeak", f"ServerQuery {cmd.split()[0]} error {code}")
                break
            if line and not line.startswith("notify"):
                result.extend(_parse(row) for row in line.split("|"))
    return result


async def execute(config: ClientConfig, command: str, instance: bool) -> Rows:
    query = config.server_query
    if query is None:
        raise ActionFailed("TeamSpeak", "ServerQuery is not configured")
    commands = [command]
    if not instance:
        port = urlsplit(f"//{config.address}").port or 9987
        commands.insert(0, f"use sid={query.server_id}" if query.server_id else f"use port={port}")
    password = query.password.get_secret_value()
    try:
        async with asyncio.timeout(query.timeout):
            if query.protocol == "ssh":
                async with (
                    asyncssh.connect(
                        query.host,
                        query.port or 10022,
                        username=query.username,
                        password=password,
                        known_hosts=str(query.known_hosts or Path.home() / ".ssh" / "known_hosts"),
                        client_keys=None,
                        agent_path=None,
                        config=None,
                    ) as conn,
                    conn.create_process(encoding=None) as proc,
                ):
                    return await _exchange(proc.stdin.write, proc.stdout.readline, commands)
            commands.insert(
                0,
                encode(
                    "login",
                    {"client_login_name": query.username, "client_login_password": password},
                ),
            )
            reader, writer = await asyncio.open_connection(
                query.host, query.port or 10011, limit=8 * 1024 * 1024
            )
            try:
                return await _exchange(writer.write, reader.readline, commands)
            finally:
                writer.close()
                await writer.wait_closed()
    except asyncssh.PermissionDenied:
        raise ActionFailed("TeamSpeak", "ServerQuery SSH authentication failed") from None
    except (asyncssh.Error, OSError, ValueError) as exc:
        raise NetworkError("TeamSpeak", f"ServerQuery failed ({type(exc).__name__})") from None
