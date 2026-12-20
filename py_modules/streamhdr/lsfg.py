"""StreamHDR's profile in LSFG-VK's configuration (version 2).

LSFG-VK 2 has no "selected profile": a program names the profile it wants, and the wrapper asks for the one
called PROFILE_NAME. The plugin only creates that profile; its settings are changed in LSFG-VK's own menu.
That menu lists a profile when it has one numeric id in active_in, so ours carries LIST_ID, which belongs to
no game. Everything else in the file is left as it is.
"""
from __future__ import annotations

import os
import re
from typing import List

from .paths import Paths

PROFILE_NAME = "StreamHDR"
LIST_ID = "999999999"

_VERSION = re.compile(r"^version\s*=\s*2\b", re.MULTILINE)
_TABLE = re.compile(r"^\s*\[")
_PROFILE_HEADER = re.compile(r"^\s*\[\[\s*profile\s*\]\]")
_OUR_NAME = re.compile(r"""^\s*name\s*=\s*(["'])%s\1\s*(#.*)?$""" % PROFILE_NAME)
_ACTIVE_IN = re.compile(r"^\s*active_in\s*=")


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError):
        return ""


def available(paths: Paths) -> bool:
    """True when LSFG-VK 2 is installed and has a version 2 configuration. Version 1 is not supported."""
    return any(os.path.isfile(path) for path in paths.lsfg_manifests) and bool(_VERSION.search(_read(paths.lsfg_config)))


def _blocks(text: str) -> List[List[str]]:
    """The file split before every table header, so that a whole table can be found."""
    blocks: List[List[str]] = [[]]
    for line in text.splitlines():
        if _TABLE.match(line):
            blocks.append([])
        blocks[-1].append(line)
    return blocks


def _is_ours(block: List[str]) -> bool:
    return bool(block and _PROFILE_HEADER.match(block[0]) and any(_OUR_NAME.match(line) for line in block))


def _join(blocks: List[List[str]]) -> str:
    return "\n".join(line for block in blocks for line in block).rstrip() + "\n"


def _replace(path: str, text: str) -> None:
    target = os.path.realpath(path)  # a linked configuration stays a link
    tmp = target + ".streamhdr-tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(tmp, os.stat(target).st_mode & 0o777)
    os.replace(tmp, target)


def ensure_profile(paths: Paths) -> None:
    """Adds our profile when it is not there. An existing one keeps the user's settings."""
    if not available(paths):
        return
    text = _read(paths.lsfg_config)
    blocks = _blocks(text)
    ours = next((block for block in blocks if _is_ours(block)), None)
    if ours is None:
        profile = '[[profile]]\nname = "%s"\nactive_in = ["%s"]\nmultiplier = 2\nflow_scale = 0.8\n' % (PROFILE_NAME, LIST_ID)
        _replace(paths.lsfg_config, text.rstrip() + "\n\n" + profile)
    elif not any(_ACTIVE_IN.match(line) for line in ours):
        ours.insert(1, 'active_in = ["%s"]' % LIST_ID)
        _replace(paths.lsfg_config, _join(blocks))


def remove_profile(paths: Paths) -> None:
    text = _read(paths.lsfg_config)
    blocks = _blocks(text)
    if any(_is_ours(block) for block in blocks):
        _replace(paths.lsfg_config, _join([block for block in blocks if not _is_ours(block)]))
