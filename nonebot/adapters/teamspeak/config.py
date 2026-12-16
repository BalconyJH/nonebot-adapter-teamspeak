from __future__ import annotations

import asyncio
from collections.abc import Callable
from hashlib import sha256
import ipaddress
import os
from pathlib import Path
import socket
import stat
from tempfile import NamedTemporaryFile
from typing import ClassVar, Literal, Self
from urllib.parse import urlsplit

from fqdn import FQDN
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

# Match the old adapter's exclusions even on systems with different device names.
_LEGACY_DEVICES = {"CON", "PRN", "AUX", "NUL"} | {
    f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(1, 10)
}


_CLIENT_SETTINGS = ConfigDict(extra="forbid", allow_inf_nan=False, hide_input_in_errors=True)


def split_address(address: str) -> tuple[str, int]:
    """直连和 ServerQuery 选服共用语音服务器地址。"""
    parsed = urlsplit(f"//{address}")
    host, port = parsed.hostname, parsed.port
    if "[" in address and not (
        address.startswith("[") and (address.endswith("]") or "]:" in address)
    ):
        raise ValueError("Invalid bracketed host")
    if (
        host is None
        or not host
        or any(ch.isspace() or ch in "/@?#" for ch in address)
        or address.endswith(":")
        or port == 0
    ):
        raise ValueError("Expected a host with an optional port")
    return host, port or 9987


class ServerQueryConfig(BaseModel):
    model_config: ClassVar[ConfigDict] = _CLIENT_SETTINGS

    host: str = Field(min_length=1)
    username: str = Field(default="serveradmin", min_length=1)
    password: SecretStr = Field(min_length=1)
    known_hosts: Path | None = None
    protocol: Literal["ssh", "raw"] = "ssh"
    port: int | None = Field(default=None, ge=1, le=65535)
    server_id: int | None = Field(default=None, gt=0)
    timeout: float = Field(default=10, gt=0)


class ClientConfig(BaseModel):
    """一个 TeamSpeak 客户端。用 self_id 区分默认身份。"""

    model_config: ClassVar[ConfigDict] = _CLIENT_SETTINGS

    self_id: str
    address: str
    direct: bool = False
    nickname: str = Field(default="NoneBot", min_length=1)
    server_token: SecretStr | None = Field(default=None, min_length=1)
    server_query: ServerQueryConfig | None = None
    server_password: SecretStr | None = None
    channel_id: int | None = Field(default=None, gt=0, le=2**64 - 1)
    channel_password: SecretStr | None = None
    identity: SecretStr | None = Field(default=None, repr=False)
    identity_file: Path | None = None
    security_level: int = Field(default=8, ge=0, le=20)
    connect_timeout: float = Field(default=20, gt=0)
    reconnect_interval: float = Field(default=5, gt=0)

    @field_validator("self_id")
    @classmethod
    def validate_self_id(cls, value: str) -> str:
        value = value.strip()
        if not value or any(ord(ch) < 32 for ch in value):
            raise ValueError("Invalid self_id")
        return value

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        if self.identity is not None:
            if self.identity_file is not None:
                raise ValueError("identity and identity_file are mutually exclusive")
            if not self.identity.get_secret_value().strip():
                raise ValueError("Empty identity")
        return self

    @field_validator("address")
    @classmethod
    def validate_address(cls, value: str) -> str:
        value = value.strip()
        host, _ = split_address(value)
        try:
            ipaddress.ip_address(host)
        except ValueError:
            domain = host.encode("idna").decode("ascii")
            # Single labels are valid Docker service names. Reject malformed numeric IPs.
            if domain.replace(".", "").isdigit() or not FQDN(domain, min_labels=1).is_valid:
                raise ValueError("Invalid host name") from None
        return value

    async def connect_address(self) -> str:
        """直连时每次重连都重新解析，避免将 Docker 服务名提交给昵称查询。"""
        if not self.direct:
            return self.address
        host, port = split_address(self.address)
        addresses = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_DGRAM)
        if not addresses:
            raise OSError(f"No UDP address for {host}")
        # Prefer IPv4 when localhost also resolves to ::1.
        family, _, _, _, endpoint = next(
            (item for item in addresses if item[0] == socket.AF_INET), addresses[0]
        )
        ip = endpoint[0]
        return f"[{ip}]:{port}" if family == socket.AF_INET6 else f"{ip}:{port}"


class Config(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)
    teamspeak_clients: list[ClientConfig] = Field(default_factory=list[ClientConfig])

    @model_validator(mode="after")
    def validate_unique_self_ids(self) -> Self:
        ids = [client.self_id for client in self.teamspeak_clients]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate TeamSpeak self_id")
        return self


def _read_identity(path: Path) -> str:
    if path.parent.is_symlink():
        raise ValueError(f"Identity directory must not be a symlink: {path.parent}")
    if path.is_symlink():
        raise ValueError(f"Identity file must not be a symlink: {path}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), encoding="utf-8") as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise ValueError(f"Not a regular identity file: {path}")
        identity = file.read().strip()
    if not identity:
        raise ValueError(f"Identity file is empty: {path}")
    return identity


def _existing_identity(path: Path) -> str | None:
    try:
        return _read_identity(path)
    except FileNotFoundError:
        return None


def _legacy_identity(self_id: str) -> str | None:
    # Only identifiers accepted by the old adapter may become literal path components.
    if (
        self_id.endswith(".")
        or self_id.partition(".")[0].upper() in _LEGACY_DEVICES
        or len(f"{self_id}.identity".encode()) > 255
        or any(ch in '<>:"/\\|?*' for ch in self_id)
    ):
        return None
    return _existing_identity(Path(".teamspeak") / f"{self_id}.identity")


def load_identity(config: ClientConfig, generate: Callable[[int], str]) -> str:
    """优先使用显式身份或旧版文件，只在没有身份时生成密钥。"""
    if config.identity is not None:
        return config.identity.get_secret_value().strip()
    path = config.identity_file
    if path is None:
        if (legacy := _legacy_identity(config.self_id)) is not None:
            return legacy

        import nonebot_plugin_localstore as store

        digest = sha256(config.self_id.encode()).hexdigest()
        # Create our own private subdirectory with mode 0700.
        path = store.get_data_dir(None) / "teamspeak" / f"{digest}.identity"

    if (existing := _existing_identity(path)) is not None:
        return existing
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    identity = generate(config.security_level).strip()
    if not identity:
        raise ValueError("Generated identity must not be empty")
    # Publish a complete, owner-only file in one step. link() never replaces a name.
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8") as temp:
        temp.write(identity)
        temp.flush()
        os.fsync(temp.fileno())
        try:
            os.link(temp.name, path)
        except FileExistsError:
            return _read_identity(path)
    return identity
