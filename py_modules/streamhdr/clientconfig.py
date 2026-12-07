"""Reads Steam's Remote Play client options (Advanced client options) from localconfig.vdf."""
from __future__ import annotations

import glob
import os
import re
from typing import Optional, Tuple

# The "ClientConfig" value is a protobuf message in hex. Its fields 2 and 3 are the resolution limit.
_CONFIG = re.compile(r'"ClientConfig"\s+"([0-9a-fA-F]+)"')
_LIMIT_WIDTH, _LIMIT_HEIGHT = 2, 3


def _varint(data: bytes, index: int) -> Tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[index]
        index += 1
        value |= (byte & 0x7F) << shift
        shift += 7
        if not byte & 0x80:
            return value, index


def _top_level_numbers(data: bytes) -> dict:
    """The varint fields of the message; other fields are skipped."""
    found: dict = {}
    index = 0
    while index < len(data):
        key, index = _varint(data, index)
        field, kind = key >> 3, key & 7
        if kind == 0:
            found[field], index = _varint(data, index)
        elif kind == 2:
            length, index = _varint(data, index)
            index += length
        elif kind == 5:
            index += 4
        elif kind == 1:
            index += 8
        else:
            break
    return found


def parse_resolution_limit(text: str) -> Optional[Tuple[int, int]]:
    """The resolution limit in a localconfig.vdf text, or None when there is none."""
    match = _CONFIG.search(text)
    if not match:
        return None
    try:
        numbers = _top_level_numbers(bytes.fromhex(match.group(1)))
    except (ValueError, IndexError):
        return None
    width, height = numbers.get(_LIMIT_WIDTH, 0), numbers.get(_LIMIT_HEIGHT, 0)
    return (width, height) if 640 <= width <= 16384 and 360 <= height <= 16384 else None


def read_resolution_limit(steam_root: str) -> Optional[Tuple[int, int]]:
    """The limit set in Steam's Remote Play client options; the newest localconfig.vdf wins."""
    files = glob.glob(os.path.join(steam_root, "userdata", "*", "config", "localconfig.vdf"))
    for path in sorted(files, key=lambda item: os.path.getmtime(item), reverse=True):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                limit = parse_resolution_limit(handle.read())
        except OSError:
            continue
        if limit:
            return limit
    return None
