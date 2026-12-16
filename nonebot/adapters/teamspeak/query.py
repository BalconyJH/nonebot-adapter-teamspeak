"""TeamSpeak command encoding."""

from collections.abc import Mapping, Sequence
import re

type Params = Mapping[str, str | int | bool]
type Rows = list[dict[str, str]]

_ESCAPE = dict(zip("\\/ |\a\b\f\n\r\t\v", "\\/spabfnrtv", strict=True))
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
