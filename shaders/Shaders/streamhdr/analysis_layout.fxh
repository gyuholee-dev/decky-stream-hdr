/*
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * How the analysis is laid over the picture, the same as CaptureHDR's viewer does: the luminance waveform at the
 * bottom right, the colour gamut diagram at the bottom left, both as high as each other on black, and the measures in
 * a black box at the top left. Every side keeps the same margin. Sizes follow the width of the picture.
 *
 * It takes the textures and measures of Lilium's HDR analysis, and is included by lilium__hdr_analysis.fx for that.
 */
#pragma once

#include "analysis_text.fxh"

texture2D TextureStreamHdrText < source = "streamhdr/analysis_text.png"; >
{
  Width = ANALYSIS_TEXT_WIDTH;
  Height = ANALYSIS_TEXT_HEIGHT;
  Format = RGBA8;
};
sampler2D SamplerStreamHdrText { Texture = TextureStreamHdrText; };

// One CSS pixel of CaptureHDR's page (1022 wide) on the picture.
#define ANALYSIS_CSS    (float(BUFFER_WIDTH) / 1022.f)
#define ANALYSIS_MARGIN round(16.f * ANALYSIS_CSS)
// A pixel of analysis_text.png on the picture.
#define ANALYSIS_TEXT_SCALE (float(BUFFER_WIDTH) / 1920.f / 2.f)

// The diagram at 0.4687 of its texture on a picture 1920 wide, the waveform's scale as high as that.
float2 AnalysisCieSize()
{
  return round(float2(CIE_BG_WIDTH, CIE_BG_HEIGHT) * (0.4687f / 1920.f * BUFFER_WIDTH));
}

float2 AnalysisWaveSize()
{
  const float2 scale = float2(TEXTURE_BRIGHTNESS_HISTOGRAM_SCALE_WIDTH, TEXTURE_BRIGHTNESS_HISTOGRAM_SCALE_HEIGHT);
  return round(scale * (AnalysisCieSize().y / scale.y));
}

// The texture shrunk to its place keeps its thin lines and marks: several samples over each pixel.
float3 AnalysisWave(float2 inside, float2 size)
{
  float3 sum = 0.f;
  [unroll] for (int y = -1; y <= 1; y++)
    [unroll] for (int x = -1; x <= 1; x++)
      sum += tex2Dlod(SamplerBrightnessHistogramFinal, float4((inside + float2(x, y) / 3.f) / size, 0.f, 0.f)).rgb;
  return sum / 9.f;
}

float3 AnalysisCie(float2 inside, float2 size)
{
  float3 sum = 0.f;
  [unroll] for (int y = 0; y < 2; y++)
    [unroll] for (int x = 0; x < 2; x++)
    {
      const float4 at = float4((inside + float2(x, y) * 0.5f - 0.25f) / size, 0.f, 0.f);
      float3 colour = pow(tex2Dlod(SamplerCie1931Current, at).rgb, 2.2f);
      colour += pow(tex2Dlod(SamplerCie1931CspTriangleBt709, at).rgb, 2.2f);
      sum += colour;
    }
  return sum / 4.f;
}

// How much of the pixel a piece of the text covers. `inside` is from the piece's top left, on the picture.
float AnalysisGlyph(float2 inside, int start, int width, int row)
{
  const float2 at = inside / ANALYSIS_TEXT_SCALE;
  if (any(at < 0.f) || at.x >= width || at.y >= ANALYSIS_TEXT_LINE)
    return 0.f;
  return tex2Dlod(SamplerStreamHdrText, float4((at + float2(start, row * ANALYSIS_TEXT_LINE))
                                               / float2(ANALYSIS_TEXT_WIDTH, ANALYSIS_TEXT_HEIGHT), 0.f, 0.f)).r;
}

// The number with its unit, ending at the right edge of its column: the pieces are walked from the right.
float AnalysisValue(float2 inside, float value, int decimals, int unit)
{
  float right = 0.f;  // of the next piece, from the column's right edge
  uint number = uint(max(value, 0.f) * pow(10.f, decimals) + 0.5f);
  float covered = 0.f;
  int digits = 1;
  for (uint rest = number; rest >= 10u; rest /= 10u)
    digits++;
  digits = max(digits, decimals + 1);
  const int count = digits + 2;  // the unit and the point
  for (int i = 0; i < count; i++)
  {
    int piece;
    if (i == 0)
      piece = unit;
    else if (i == decimals + 1)
      piece = ANALYSIS_PIECE_POINT;
    else
    {
      piece = int(number % 10u);
      number /= 10u;
    }
    right -= ANALYSIS_PIECE_WIDTH[piece] * ANALYSIS_TEXT_SCALE;
    covered += AnalysisGlyph(inside - float2(right, 0.f), ANALYSIS_PIECE_START[piece], ANALYSIS_PIECE_WIDTH[piece], 6);
  }
  return covered;
}

// The box of the measures over `colour` (linear BT.709, in nits).
float3 AnalysisBox(float3 colour, float2 position, float white)
{
  const float css = ANALYSIS_CSS;
  const float line_height = ANALYSIS_TEXT_LINE * ANALYSIS_TEXT_SCALE;
  const float2 padding = float2(14.f, 10.f) * css;
  const float label_width = ANALYSIS_LABEL_WIDTH * ANALYSIS_TEXT_SCALE;
  const float2 size = round(float2(label_width + (16.f + 96.f) * css, 6.f * line_height) + 2.f * padding);
  const float2 inside = position - ANALYSIS_MARGIN;
  if (any(inside < 0.f) || any(inside >= size))
    return colour;
  const float radius = 4.f * css;
  if (length(max(abs(inside - size * 0.5f) - (size * 0.5f - radius), 0.f)) > radius)
    return colour;

  const float2 text = inside - padding;
  const int row = int(floor(text.y / line_height));
  if (row < 0 || row > 5)
    return 0.f;
  const float2 in_row = float2(text.x, text.y - row * line_height);

  // #c3c8cc for the labels, white for the values
  const float3 label = pow(float3(195.f, 200.f, 204.f) / 255.f, 2.2f);
  float3 result = label * AnalysisGlyph(in_row, 0, ANALYSIS_LABEL_WIDTH, row);

  static const int2 where[6] = { COORDS_SHOW_MAXCLL, COORDS_SHOW_AVGCLL, COORDS_SHOW_MINCLL,
                                 COORDS_SHOW_PERCENTAGE_BT709, COORDS_SHOW_PERCENTAGE_DCI_P3,
                                 COORDS_SHOW_PERCENTAGE_BT2020 };
  const float column_right = label_width + (16.f + 96.f) * css;
  if (text.x > label_width)
  {
    const int decimals = row < 2 ? 1 : row == 2 ? 4 : 2;
    result += AnalysisValue(in_row - float2(column_right, 0.f), tex2Dfetch(SamplerConsolidated, where[row]), decimals,
                            row < 3 ? ANALYSIS_PIECE_NIT : ANALYSIS_PIECE_PERCENT);
  }
  return saturate(result) * white;
}
