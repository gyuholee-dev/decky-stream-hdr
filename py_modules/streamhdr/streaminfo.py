"""What the running stream looks like, read from the logs Steam and its streaming client write.

Nothing here watches or polls: the panel asks when it is shown. A value that cannot be told is None.
"""
from __future__ import annotations

import glob
import os
import re
from typing import Any, Dict, Optional

# The client writes its log anew for every stream. Steam's console log keeps growing, so only its end is read.
TAIL_BYTES = 2 * 1024 * 1024

# Steam logs this once when it starts a streaming client; what follows belongs to that stream.
CONSOLE_START = "appid(streaming_client.real)"

_COLORSPACE = re.compile(r"Created \w+ renderer .* using the (HDR10|sRGB) colorspace")
_SIZE = re.compile(r"Video size: (\d+x\d+)")
_DECODER = re.compile(r"(Pyrowave|VAAPI) .*decoding")
_DECODER_NAMES = {"Pyrowave": "PyroWave", "VAAPI": "VAAPI"}
_PEAK = re.compile(r"mastering luminance: min [\d.]+ nits, max ([\d.]+) nits")


def read_tail(path: str, limit: int = TAIL_BYTES) -> str:
    """The end of a text file, or an empty string when it cannot be read."""
    try:
        with open(path, "rb") as handle:
            handle.seek(0, 2)
            handle.seek(max(0, handle.tell() - limit))
            return handle.read().decode("utf-8", "replace")
    except OSError:
        return ""


def _last(pattern: "re.Pattern[str]", text: str) -> Optional[str]:
    found = pattern.findall(text)
    return found[-1] if found else None


def parse_client_log(text: str) -> Dict[str, Any]:
    decoder = _last(_DECODER, text)
    return {
        "colorspace": _last(_COLORSPACE, text),
        "size": _last(_SIZE, text),
        "codec": _DECODER_NAMES[decoder] if decoder else None,
    }


def read_host_gamut(path: str) -> Optional[str]:
    """The gamut and range of the video the host sends, as the injected library reported them."""
    value = read_tail(path).strip()
    return value if re.fullmatch(r"BT\.(2020|709) (HDR|SDR)", value) else None


def display_peak(drm_dir: str) -> Optional[int]:
    """The peak brightness of the display in use, in nits, from the HDR block of its EDID. An external display
    that is on wins over the built-in panel (eDP), as that is the one gamescope draws on."""
    for connector in sorted(glob.glob(os.path.join(drm_dir, "card*-*")), key=lambda path: ("-eDP-" in path, path)):
        try:
            with open(os.path.join(connector, "enabled"), encoding="ascii") as handle:
                if handle.read().strip() != "enabled":
                    continue
            with open(os.path.join(connector, "edid"), "rb") as handle:
                return _edid_peak(handle.read())
        except OSError:
            continue
    return None


def _edid_peak(edid: bytes) -> Optional[int]:
    """"Desired content max luminance" of the HDR static metadata block in a CTA-861 extension."""
    for start in range(128, len(edid) - 127, 128):
        block = edid[start : start + 128]
        if block[0] != 2:
            continue
        index = 4
        while index < min(block[2], 127):
            tag, length = block[index] >> 5, block[index] & 31
            data = block[index + 1 : index + 1 + length]
            if tag == 7 and len(data) >= 4 and data[0] == 6 and data[3]:
                return round(50 * 2 ** (data[3] / 32))
            index += length + 1
    return None


def parse_peak(text: str, paper_white: int) -> Optional[float]:
    """The peak luminance of the current stream, in nits.

    After the client starts, its own surfaces are logged first, with the paper white as their peak; the value
    that came with the stream follows a few seconds later. Until a different value shows up, it is unknown."""
    start = text.rfind(CONSOLE_START)
    if start < 0:
        return None
    values = [float(value) for value in _PEAK.findall(text[start:])]
    if not values or all(abs(value - paper_white) < 0.5 for value in values):
        return None
    return values[-1]
