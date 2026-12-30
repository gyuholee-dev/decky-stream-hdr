"""Builds 3D LUTs (.cube) that change contrast, gamma and saturation of PQ-encoded BT.2020 HDR output.

gamescope applies GAMESCOPE_COLOR_LOOK_PQ to HDR output, with input and output both PQ encoded
BT.2020. Each LUT cell is decoded to linear nits, adjusted and PQ encoded again:

* gain (the content brightness relative to what the stream started with) scales the luminance first;
* gamma moves the middle of the PQ signal between black and the display's peak up (above 50) or down, like
  dragging the middle of an image editor's curve; black and the peak stay, the rest follows a power curve;
* contrast is an S curve in the PQ signal around a mid tone that follows the paper white: below it gets darker,
  from it up to the display's peak gets brighter (and the other way round below 50); black, the mid tone and
  the peak do not move;
* both act on luminance only (colors keep their hue), then saturation is scaled around that luminance.
"""
from __future__ import annotations

import glob
import math
import os
import threading
from typing import Dict, List, NamedTuple, Sequence

from .options import GAMMA_REACH, LOOK_OPTIONS, SPEC

LUT_SIZE = 17  # gamescope's internal 3D LUT size

# The mid tone contrast turns around, relative to the paper white (ITU-R BT.2408: 26 nits grey, 203 nits white).
CONTRAST_PIVOT_RATIO = 0.13
# The slope of the contrast curve at the mid tone for every 5% from 0% to 200% (the settings 0 to 100, 50 being
# 100%). The slopes are chosen so that every step changes the picture by the same amount (the mean change of the PQ
# signal over tones spread evenly from 0.5 to 400 nits, at 200 nits paper white and 1107 nits peak). 0% is flat.
CONTRAST_STEP = 0.05
CONTRAST_SLOPES = (
    0.0, 0.0365, 0.0741, 0.1126, 0.1523, 0.1931, 0.2351, 0.2784, 0.323, 0.3691,
    0.4166, 0.4658, 0.5166, 0.5693, 0.6239, 0.6805, 0.7394, 0.8005, 0.8642, 0.9307,
    1.0, 1.0725, 1.1485, 1.2282, 1.3119, 1.4, 1.493, 1.5912, 1.6954, 1.806,
    1.9238, 2.0496, 2.1845, 2.3294, 2.4859, 2.6555, 2.84, 3.0418, 3.2638, 3.5093,
    3.7826,
)
# Used when the display does not tell its peak brightness.
DEFAULT_PEAK_NITS = 1000

PQ_M1 = 2610 / 16384
PQ_M2 = 2523 / 4096 * 128
PQ_C1 = 3424 / 4096
PQ_C2 = 2413 / 4096 * 32
PQ_C3 = 2392 / 4096 * 32
PQ_PEAK_NITS = 10000.0
BT2020_LUMA = (0.2627, 0.6780, 0.0593)


class Look(NamedTuple):
    saturation: int  # 0 to 100, 50 unchanged
    contrast: int  # 0 to 100, 50 unchanged
    gamma: int  # 0 to 100, 50 unchanged
    pivot: int  # nits; the paper white the stream is drawn with
    gain: int = 100  # percent; content brightness now / content brightness the stream started with
    peak: int = DEFAULT_PEAK_NITS  # nits; the display's peak brightness, where contrast ends

    @property
    def is_neutral(self) -> bool:
        """True when nothing is changed, so no color table is needed."""
        return self.gain == 100 and all(getattr(self, name) == SPEC[name]["neutral"] for name in LOOK_OPTIONS)


def decode_pq(encoded: float) -> float:
    powered = encoded ** (1 / PQ_M2)
    numerator = max(powered - PQ_C1, 0.0)
    denominator = PQ_C2 - PQ_C3 * powered
    return PQ_PEAK_NITS * (numerator / denominator) ** (1 / PQ_M1)


def encode_pq(nits: float) -> float:
    normalized = min(max(nits / PQ_PEAK_NITS, 0.0), 1.0)
    powered = normalized ** PQ_M1
    return ((PQ_C1 + PQ_C2 * powered) / (1 + PQ_C3 * powered)) ** PQ_M2


def luminance(linear_rgb: Sequence[float]) -> float:
    return sum(weight * channel for weight, channel in zip(BT2020_LUMA, linear_rgb))


def scale_saturation(linear_rgb: Sequence[float], factor: float) -> List[float]:
    luma = luminance(linear_rgb)
    return [max(luma + factor * (channel - luma), 0.0) for channel in linear_rgb]


def contrast_slope(contrast: float) -> float:
    """The slope at the mid tone for a contrast setting (1.0 is 100%), from CONTRAST_SLOPES."""
    position = min(max(contrast / CONTRAST_STEP, 0.0), len(CONTRAST_SLOPES) - 1.0)
    index = min(int(position), len(CONTRAST_SLOPES) - 2)
    low, high = CONTRAST_SLOPES[index], CONTRAST_SLOPES[index + 1]
    return low + (high - low) * (position - index)


def gamma_exponent(setting: float) -> float:
    """The power curve that puts the middle of the signal where the gamma setting (0 to 100) says."""
    return math.log(0.5) / math.log(0.5 + (setting - 50) / 50 * GAMMA_REACH)


def _levels(nits: float, gamma: float, peak: float) -> float:
    """A power curve between black and `peak`, on the PQ signal: out = in ^ (1 / gamma)."""
    value, top = encode_pq(nits), encode_pq(peak)
    if value >= top:
        return nits
    return decode_pq(top * (value / top) ** (1.0 / gamma))


def _s_curve(nits: float, contrast: float, middle: float, peak: float) -> float:
    """Two power curves in PQ that meet at `middle` with the slope contrast_slope() and end at black and `peak`."""
    value, center, top = encode_pq(nits), encode_pq(middle), encode_pq(peak)
    if value >= top or center >= top:
        return nits
    slope = contrast_slope(contrast)
    if value <= center:
        return decode_pq(center * (value / center) ** slope)
    return decode_pq(top - (top - center) * ((top - value) / (top - center)) ** slope)


def tone(nits: float, contrast: float, gamma: float, pivot: float, peak: float = DEFAULT_PEAK_NITS) -> float:
    """New luminance for `nits`. gamma above 1 brightens, below 1 darkens ."""
    if nits <= 0.0:
        return 0.0
    if gamma != 1.0:
        nits = _levels(nits, gamma, peak)
    if contrast != 1.0:
        nits = _s_curve(nits, contrast, pivot * CONTRAST_PIVOT_RATIO, peak)
    return nits


def uniforms(look: Look) -> Dict[str, float]:
    """The same settings for the ReShade effects (adjust.fxh), by their source names. The effects do the adjustment
    while an HDR visualization is shown, so that it judges the adjusted picture."""
    return {
        "streamhdr_gain": look.gain / 100.0,
        "streamhdr_slope": contrast_slope(look.contrast / 50.0),
        "streamhdr_gamma": gamma_exponent(look.gamma),
        "streamhdr_pivot": look.pivot * CONTRAST_PIVOT_RATIO,
        "streamhdr_peak": float(look.peak),
        "streamhdr_saturation": look.saturation / 50.0,
    }


def lut_text(
    saturation: float,
    size: int = LUT_SIZE,
    contrast: float = 1.0,
    gamma: float = 1.0,
    pivot: float = 200.0,
    gain: float = 1.0,
    peak: float = DEFAULT_PEAK_NITS,
) -> str:
    title = "StreamHDR PQ BT.2020 saturation %.2f contrast %.2f gamma %.2f pivot %.0f gain %.2f peak %.0f" % (saturation, contrast, gamma, pivot, gain, peak)
    lines = ['TITLE "%s"' % title, "LUT_3D_SIZE %d" % size]
    decoded = [decode_pq(index / (size - 1)) for index in range(size)]  # reused for every axis
    adjust_tone = contrast != 1.0 or gamma != 1.0
    for blue in range(size):
        for green in range(size):
            for red in range(size):  # .cube order: red changes fastest
                rgb = [decoded[red] * gain, decoded[green] * gain, decoded[blue] * gain]
                if adjust_tone:
                    luma = luminance(rgb)
                    if luma > 0.0:
                        factor = tone(luma, contrast, gamma, pivot, peak) / luma
                        rgb = [channel * factor for channel in rgb]
                rgb = scale_saturation(rgb, saturation)
                lines.append(" ".join("%.6f" % encode_pq(value) for value in rgb))
    return "\n".join(lines) + "\n"


def lut_filename(look: Look) -> str:
    # One file per setting: gamescope re-reads the LUT when the atom value changes,
    # so a new setting always points at a different path.
    return "look_pq_v5_s%03d_c%03d_g%03d_p%03d_b%03d_m%05d.cube" % look


def lut_text_for(look: Look) -> str:
    return lut_text(look.saturation / 50.0, contrast=look.contrast / 50.0, gamma=gamma_exponent(look.gamma), pivot=float(look.pivot), gain=look.gain / 100.0, peak=float(look.peak))


def ensure_lut(luts_dir: str, look: Look) -> str:
    """Create the LUT file for `look` if missing and return its path."""
    path = os.path.join(luts_dir, lut_filename(look))
    if os.path.isfile(path):
        return path
    os.makedirs(luts_dir, exist_ok=True)
    tmp = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    with open(tmp, "w", encoding="ascii") as handle:
        handle.write(lut_text_for(look))
    os.replace(tmp, path)
    return path


def prune(luts_dir: str, keep: str) -> None:
    """Delete LUT files other than `keep`, so dragging a slider does not fill the disk."""
    for path in glob.glob(os.path.join(luts_dir, "look_pq_*")):
        if path != keep:
            try:
                os.remove(path)
            except OSError:
                pass
