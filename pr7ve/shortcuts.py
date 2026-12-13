"""Keyboard Customization (Resolve's DaVinci Resolve > Keyboard Customization), no Qt.

The window's commands keep their Resolve keys as the defaults; the user's changes are {command key: [key, ...]} in
the `shortcuts` setting (JSON), only for commands that differ from their default ([] = no key). A key belongs to one
command at a time: `taken_by` finds the holder so the window can ask before moving it.
"""
from __future__ import annotations

import json


def load(raw: str) -> dict:
    """The setting's text -> {command: [keys]}; anything that isn't a list of key texts is dropped."""
    try:
        d = json.loads(raw or "{}")
    except ValueError:
        return {}
    if not isinstance(d, dict):
        return {}
    return {str(k): [str(s) for s in v if str(s)] for k, v in d.items()
            if isinstance(v, list) and all(isinstance(s, str) for s in v)}


def effective(defaults: dict, custom: dict) -> dict:
    """Every command's keys: the user's where changed (and still a command), else the default."""
    return {k: list(custom.get(k, v)) for k, v in defaults.items()}


def taken_by(keys_now: dict, key: str, but: str | None = None) -> str | None:
    """The command holding `key` (case of letters ignored, as Qt's key texts), other than `but`."""
    want = key.casefold()
    return next((c for c, ks in keys_now.items() if c != but and any(s.casefold() == want for s in ks)), None)


def change(defaults: dict, custom: dict, command: str, keys: list[str]) -> dict:
    """The new user changes after giving `command` exactly `keys` and taking those keys from any other command."""
    if command not in defaults:
        raise KeyError(command)
    now = effective(defaults, custom)
    keys = [k for i, k in enumerate(keys) if k and k.casefold() not in {x.casefold() for x in keys[:i]}]
    for k in keys:
        other = taken_by(now, k, but=command)
        if other:
            now[other] = [s for s in now[other] if s.casefold() != k.casefold()]
    now[command] = keys
    return {c: v for c, v in now.items() if v != defaults[c]}


def dump(custom: dict) -> str:
    return json.dumps(custom, sort_keys=True)
