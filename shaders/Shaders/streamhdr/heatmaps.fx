/*
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * The heatmaps of StreamHDR, one technique each. The technique number is what gamescope is told, so the order
 * of the techniques matters: 0 heatmap, 1 extended heatmap, 2 classic heatmap.
 *
 * The colour steps of the heatmap and the classic heatmap are those of gamescope's debug heatmaps
 * (src/shaders/heatmap.h; the classic one follows Microsoft's D2DAdvancedColorImages sample). The extended
 * heatmap is that of Lilium's HDR analysis effect with its 10000 nits range.
 *
 * The heatmaps show the picture with the color adjustment (adjust.fxh); their own colors are not adjusted.
 */

#include "adjust.fxh"

// The brightness of white in a heatmap. The effect must have at least one setting: gamescope makes a buffer as
// large as the settings, and with none of them that buffer is empty and gamescope crashes.
uniform float WHITE_NITS
<
  ui_label = "white";
> = 80.0;

float3 PqToNits(float3 value)
{
  const float3 p = pow(max(value, 0.0), 1.0 / 78.84375);
  return pow(max(p - 0.8359375, 0.0) / (18.8515625 - 18.6875 * p), 1.0 / 0.1593017578125) * 10000.0;
}

float3 NitsToPq(float3 nits)
{
  const float3 p = pow(max(nits, 0.0) / 10000.0, 0.1593017578125);
  return pow((0.8359375 + 18.8515625 * p) / (1.0 + 18.6875 * p), 78.84375);
}

// The pixel in nits, in the primaries it came in: BT.2020 for PQ, BT.709 for scRGB.
float3 SourceNits(float3 pixel)
{
#ifdef SOURCE_PQ
  return PqToNits(pixel);
#else
  return pixel * 80.0;
#endif
}

float Luminance(float3 nits)
{
#ifdef SOURCE_PQ
  return max(dot(nits, float3(0.2627002, 0.6779981, 0.0593017)), 0.0);
#else
  return max(dot(nits, float3(0.2126390, 0.7151687, 0.0721923)), 0.0);
#endif
}

// A heatmap colour (linear BT.709, 1 is white) as the screen takes it.
float3 Encode(float3 colour)
{
#ifdef SOURCE_PQ
  const float3 nits = colour * WHITE_NITS;
  return NitsToPq(float3(dot(nits, float3(0.6274039, 0.3292830, 0.0433131)),
                         dot(nits, float3(0.0690973, 0.9195404, 0.0113623)),
                         dot(nits, float3(0.0163914, 0.0880133, 0.8955953))));
#else
  return colour * WHITE_NITS / 80.0;
#endif
}

float Step(float value, float from, float to)
{
  return (value - from) / (to - from);
}

// Gamescope writes these colours as ordinary picture values, so they are made linear here.
float3 Gamma(float3 colour)
{
  return pow(max(colour, 0.0), 2.2);
}

float3 HardColour(float y)
{
  const float3 grey = (y / 203.0 * 0.25).xxx;
  if (y <= 203.0)
    return grey;
  if (y <= 500.0)
    return lerp(grey, float3(0.15, 1.0, 0.15), 0.25 * Step(y, 203.0, 500.0));
  if (y <= 1000.0)
    return lerp(grey, float3(1.0, 1.0, 0.15), 0.25 + 0.75 * Step(y, 500.0, 1000.0));
  return lerp(float3(1.0, 1.0, 0.15), float3(1.0, 0.15, 0.15), saturate(0.25 + 0.75 * Step(y, 1000.0, 5000.0)));
}

float3 ExtendedColour(float y)
{
  if (y <= 100.0)
    return (y / 100.0 * 0.25).xxx;
  if (y <= 203.0)
    return float3(0.0, 1.0, 1.0 - Step(y, 100.0, 203.0));
  if (y <= 400.0)
    return float3(Step(y, 203.0, 400.0), 1.0, 0.0);
  if (y <= 1000.0)
    return float3(1.0, 1.0 - Step(y, 400.0, 1000.0), 0.0);
  if (y <= 4000.0)
    return float3(1.0, 0.0, Step(y, 1000.0, 4000.0));
  if (y <= 10000.0)
    return float3(max(1.0 - Step(y, 4000.0, 10000.0), 0.0), 0.0, 1.0);
  return float3(6.25, 0.0, 0.0);
}

float3 ClassicColour(float y)
{
  if (y <= 3.16)
    return float3(0.0, 0.0, Step(y, 0.0, 3.16));
  if (y <= 10.0)
    return float3(0.0, Step(y, 3.16, 10.0), 1.0);
  if (y <= 31.6)
    return float3(0.0, 1.0, 1.0 - Step(y, 10.0, 31.6));
  if (y <= 100.0)
    return float3(Step(y, 31.6, 100.0), 1.0, 0.0);
  if (y <= 316.0)
    return float3(1.0, lerp(1.0, 0.2, Step(y, 100.0, 316.0)), 0.0);
  if (y <= 1000.0)
    return float3(1.0, lerp(0.2, 0.0, Step(y, 316.0, 1000.0)), 0.0);
  if (y <= 3160.0)
    return float3(1.0, 0.0, Step(y, 1000.0, 3160.0));
  return float3(1.0, saturate(Step(y, 3160.0, 10000.0)), 1.0);
}

// On a screen that is not HDR the picture is left as it is.
#if defined(SOURCE_PQ) || defined(SOURCE_SCRGB)
  #define HEATMAP(expression) return float4(Encode(expression), 1.0);
#else
  #define HEATMAP(expression) return pixel;
#endif

float4 HardPS(float4 position : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
  const float4 pixel = tex2D(ReShade::BackBuffer, texcoord);
  const float3 nits = SourceNits(StreamHdrAdjust(pixel.rgb));
  HEATMAP(Gamma(HardColour(max(max(max(nits.r, nits.g), nits.b), 0.0))))
}

float4 ExtendedPS(float4 position : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
  const float4 pixel = tex2D(ReShade::BackBuffer, texcoord);
  HEATMAP(ExtendedColour(Luminance(SourceNits(StreamHdrAdjust(pixel.rgb)))))
}

float4 ClassicPS(float4 position : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
  const float4 pixel = tex2D(ReShade::BackBuffer, texcoord);
  HEATMAP(Gamma(ClassicColour(Luminance(SourceNits(StreamHdrAdjust(pixel.rgb))))))
}

technique StreamHDR_Heatmap
{
  pass { VertexShader = PostProcessVS; PixelShader = HardPS; }
}

technique StreamHDR_HeatmapExtended
{
  pass { VertexShader = PostProcessVS; PixelShader = ExtendedPS; }
}

technique StreamHDR_HeatmapClassic
{
  pass { VertexShader = PostProcessVS; PixelShader = ClassicPS; }
}
