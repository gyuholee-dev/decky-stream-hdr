"""What the running stream looks like, read from the logs Steam and its streaming client write.

Nothing here watches or polls: the panel asks when it is shown. A value that cannot be told is None.
"""
from __future__ import annotations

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
