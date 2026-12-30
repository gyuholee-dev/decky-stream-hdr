#!/usr/bin/env python3
"""Draws the text of the analysis effect's box into a texture and writes where each piece is.

    python3 scripts/make-analysis-font.py <folder with NotoSans-Regular.ttf and NotoSans-Bold.ttf> <repository root>

Needs Pillow. Writes shaders/Textures/streamhdr/analysis_text.png and shaders/Shaders/streamhdr/analysis_text.fxh.
The sizes are those of CaptureHDR's box on a screen 1920 wide (CSS px of Steam's 1022 wide page), drawn twice as large.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

fonts, root = sys.argv[1], sys.argv[2]
CSS = 1920 / 1022
TWICE = 2
FONT, LINE = round(14 * CSS * TWICE), round(20 * CSS * TWICE)
regular = ImageFont.truetype(os.path.join(fonts, "NotoSans-Regular.ttf"), FONT)
bold = ImageFont.truetype(os.path.join(fonts, "NotoSans-Bold.ttf"), FONT)

LABELS = ["maxCLL", "avgCLL", "minCLL", "BT.709", "DCI-P3", "BT.2020"]
PIECES = list("0123456789") + [".", " nit", "%"]  # the values are made of these, in bold
widths = [int(bold.getlength(piece) + 0.5) for piece in PIECES]
starts = [sum(widths[:i]) + 4 * i for i in range(len(PIECES))]  # apart, so sampling does not take a neighbour
label_width = max(int(regular.getlength(label) + 0.5) for label in LABELS)

width = max(label_width, starts[-1] + widths[-1])
image = Image.new("L", (width, LINE * (len(LABELS) + 1)), 0)
draw = ImageDraw.Draw(image)
for row, label in enumerate(LABELS):
    draw.text((0, row * LINE + LINE / 2), label, font=regular, fill=255, anchor="lm")
for piece, start in zip(PIECES, starts):
    draw.text((start, len(LABELS) * LINE + LINE / 2), piece, font=bold, fill=255, anchor="lm")
texture = os.path.join(root, "shaders", "Textures", "streamhdr", "analysis_text.png")
Image.merge("RGBA", (image, image, image, Image.new("L", image.size, 255))).save(texture, optimize=True)

with open(os.path.join(root, "shaders", "Shaders", "streamhdr", "analysis_text.fxh"), "w", encoding="ascii") as handle:
    handle.write("""// Written by scripts/make-analysis-font.py: where the pieces of analysis_text.png are, in its pixels (twice the size
// they have on a screen 1920 wide). Its letters are Noto Sans.
#pragma once

#define ANALYSIS_TEXT_WIDTH  %d
#define ANALYSIS_TEXT_HEIGHT %d
#define ANALYSIS_TEXT_LINE   %d
#define ANALYSIS_LABEL_WIDTH %d

static const int ANALYSIS_PIECE_START[%d] = { %s };
static const int ANALYSIS_PIECE_WIDTH[%d] = { %s };
#define ANALYSIS_PIECE_POINT   10
#define ANALYSIS_PIECE_NIT     11
#define ANALYSIS_PIECE_PERCENT 12
""" % (image.width, image.height, LINE, label_width, len(PIECES), ", ".join(map(str, starts)),
       len(PIECES), ", ".join(map(str, widths))))
print(image.size, label_width, widths)
