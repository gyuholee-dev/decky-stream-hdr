/*
 * SPDX-License-Identifier: GPL-3.0-only
 *
 * The color adjustment of StreamHDR: contrast, gamma, saturation and the change of the content brightness during
 * a stream, for the HDR visualizations to judge the adjusted picture (without one, gamescope's color table does the
 * adjustment). The calculation is that of py_modules/streamhdr/look.py. The plugin sets the values while the
 * effect runs (gamescope's gamescope_reshade protocol), so a change does not compile the effect again.
 *
 * The values also keep the effects from having none: gamescope crashes on an effect without a uniform variable.
 */
#pragma once

// Lilium's analysis has included it by another path by then, which "#pragma once" does not see as the same file.
#ifndef BUFFER_SCREEN_SIZE
  #include "ReShade.fxh"
#endif

#if (BUFFER_COLOR_SPACE == 3 && BUFFER_COLOR_BIT_DEPTH == 10)
  #define SOURCE_PQ
#elif (BUFFER_COLOR_SPACE == 2)
  #define SOURCE_SCRGB
#endif

uniform float STREAMHDR_GAIN < source = "streamhdr_gain"; defaultValue = 1.0; >;
uniform float STREAMHDR_SLOPE < source = "streamhdr_slope"; defaultValue = 1.0; >;          // contrast
uniform float STREAMHDR_GAMMA < source = "streamhdr_gamma"; defaultValue = 1.0; >;
uniform float STREAMHDR_PIVOT < source = "streamhdr_pivot"; defaultValue = 26.0; >;         // nits, for the contrast
uniform float STREAMHDR_PEAK < source = "streamhdr_peak"; defaultValue = 1000.0; >;         // nits
uniform float STREAMHDR_SATURATION < source = "streamhdr_saturation"; defaultValue = 1.0; >;

float StreamHdrPqEncode(float nits)
{
  const float p = pow(saturate(nits / 10000.0), 0.1593017578125);
  return pow((0.8359375 + 18.8515625 * p) / (1.0 + 18.6875 * p), 78.84375);
}

float StreamHdrPqDecode(float value)
{
  const float p = pow(max(value, 0.0), 1.0 / 78.84375);
  return pow(max(p - 0.8359375, 0.0) / (18.8515625 - 18.6875 * p), 1.0 / 0.1593017578125) * 10000.0;
}

float3 StreamHdrPqEncode3(float3 n) { return float3(StreamHdrPqEncode(n.r), StreamHdrPqEncode(n.g), StreamHdrPqEncode(n.b)); }
float3 StreamHdrPqDecode3(float3 v) { return float3(StreamHdrPqDecode(v.r), StreamHdrPqDecode(v.g), StreamHdrPqDecode(v.b)); }

// look.py _levels()
float StreamHdrLevels(float nits)
{
  const float value = StreamHdrPqEncode(nits), top = StreamHdrPqEncode(STREAMHDR_PEAK);
  if (value >= top)
    return nits;
  return StreamHdrPqDecode(top * pow(value / top, 1.0 / STREAMHDR_GAMMA));
}

// look.py _s_curve()
float StreamHdrSCurve(float nits)
{
  const float value = StreamHdrPqEncode(nits), center = StreamHdrPqEncode(STREAMHDR_PIVOT), top = StreamHdrPqEncode(STREAMHDR_PEAK);
  if (value >= top || center >= top)
    return nits;
  if (value <= center)
    return StreamHdrPqDecode(center * pow(value / center, STREAMHDR_SLOPE));
  return StreamHdrPqDecode(top - (top - center) * pow((top - value) / (top - center), STREAMHDR_SLOPE));
}

// Linear BT.2020 nits in and out.
float3 StreamHdrLook(float3 nits)
{
  float3 rgb = nits * STREAMHDR_GAIN;
  const float3 weights = float3(0.2627, 0.6780, 0.0593);
  float luma = dot(rgb, weights);
  const bool gamma = abs(STREAMHDR_GAMMA - 1.0) > 0.000001, contrast = abs(STREAMHDR_SLOPE - 1.0) > 0.000001;
  if (luma > 0.0 && (gamma || contrast))
  {
    float toned = luma;
    if (gamma)
      toned = StreamHdrLevels(toned);
    if (contrast)
      toned = StreamHdrSCurve(toned);
    rgb *= toned / luma;
  }
  luma = dot(rgb, weights);
  return max(luma + STREAMHDR_SATURATION * (rgb - luma), 0.0);
}

bool StreamHdrNeutral()
{
  return abs(STREAMHDR_GAIN - 1.0) < 0.000001 && abs(STREAMHDR_SLOPE - 1.0) < 0.000001
      && abs(STREAMHDR_GAMMA - 1.0) < 0.000001 && abs(STREAMHDR_SATURATION - 1.0) < 0.000001;
}

// The pixel with the adjustment, in the encoding it came in: PQ BT.2020, or scRGB (linear BT.709, 1 is 80 nits).
// A picture that is not HDR is left as it is.
float3 StreamHdrAdjust(float3 pixel)
{
#ifdef SOURCE_PQ
  if (StreamHdrNeutral())
    return pixel;
  return StreamHdrPqEncode3(StreamHdrLook(StreamHdrPqDecode3(pixel)));
#elif defined(SOURCE_SCRGB)
  if (StreamHdrNeutral())
    return pixel;
  const float3 nits = pixel * 80.0;
  const float3 wide = float3(dot(nits, float3(0.6274039, 0.3292830, 0.0433131)),
                             dot(nits, float3(0.0690973, 0.9195404, 0.0113623)),
                             dot(nits, float3(0.0163914, 0.0880133, 0.8955953)));
  const float3 result = StreamHdrLook(clamp(wide, 0.0, 10000.0));
  return float3(dot(result, float3(1.6604910, -0.5876411, -0.0728499)),
                dot(result, float3(-0.1245505, 1.1328999, -0.0083494)),
                dot(result, float3(-0.0181508, -0.1005789, 1.1187297))) / 80.0;
#else
  return pixel;
#endif
}

float4 StreamHdrAdjustPS(float4 position : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
  const float4 pixel = tex2D(ReShade::BackBuffer, texcoord);
  return float4(StreamHdrAdjust(pixel.rgb), pixel.a);
}

// For an effect of several passes: gamescope's passes all read the game's picture, not what the pass before drew,
// so the adjusted picture is drawn into a texture first and the other passes read that one.
#ifdef STREAMHDR_ADJUSTED_TEXTURE
texture2D StreamHdrAdjustedTexture { Width = BUFFER_WIDTH; Height = BUFFER_HEIGHT; Format = RGBA16F; };
sampler2D StreamHdrAdjusted { Texture = StreamHdrAdjustedTexture; };
#endif
