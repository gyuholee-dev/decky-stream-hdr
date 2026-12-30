// Written by scripts/make-analysis-font.py: where the pieces of analysis_text.png are, in its pixels (twice the size
// they have on a screen 1920 wide). Its letters are Noto Sans.
#pragma once

#define ANALYSIS_TEXT_WIDTH  498
#define ANALYSIS_TEXT_HEIGHT 525
#define ANALYSIS_TEXT_LINE   75
#define ANALYSIS_LABEL_WIDTH 196

static const int ANALYSIS_PIECE_START[13] = { 0, 34, 68, 102, 136, 170, 204, 238, 272, 306, 340, 359, 450 };
static const int ANALYSIS_PIECE_WIDTH[13] = { 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 15, 87, 48 };
#define ANALYSIS_PIECE_POINT   10
#define ANALYSIS_PIECE_NIT     11
#define ANALYSIS_PIECE_PERCENT 12
