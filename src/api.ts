import { callable } from "@decky/api";

import type { ErrorInfo } from "./strings";

// The names of the options: see py_modules/streamhdr/options.json.
export type OptionName = "hdr_enabled" | "lsfg_enabled" | "paper_white" | "contrast" | "gamma" | "saturation";

// What is drawn over the screen to inspect HDR.
export type Visualization = "off" | "analysis" | "heatmap" | "heatmap_extended" | "heatmap_classic";

// Steam's performance overlay of a stream.
export type PerformanceOverlay = "off" | "icon" | "details";

export interface WrapperStatus {
  client_found: boolean;
  wrapped: boolean;
  original_saved: boolean;
  shim_installed: boolean;
  enabled: boolean;
}

export interface Status {
  hdr_enabled: boolean;
  hdr_active: boolean;
  lsfg_enabled: boolean;
  lsfg_available: boolean; // LSFG-VK is installed
  saturation: number;
  paper_white: number;
  contrast: number;
  gamma: number; // hundredths: 100 means 1.00
  streaming: boolean;
  wrapper: WrapperStatus;
  error: ErrorInfo | null;
  look_error: ErrorInfo | null;
  paper_white_error: ErrorInfo | null;
}

// What the running stream looks like; null where it is not known.
export interface StreamInfo {
  visualization: Visualization | null; // what is drawn over the screen now
  colorspace: "HDR10" | "sRGB" | null; // what the client's renderer was created with
  codec: string | null;
  size: string | null; // e.g. "1920x1200"
  peak: number | null; // nits
  display_hdr: boolean | null; // whether gamescope drives the display in HDR
  input_gain: number | null; // the gain the brightness slider applies in HDR
}

// Thin wrappers around backend methods defined in main.py.
export const getStatus = callable<[], Status>("get_status");
export const setOption = callable<[name: OptionName, value: number | boolean], Status>("set_option");
export const resetSettings = callable<[], Status>("reset_settings");
export const setVisualization = callable<[mode: Visualization], StreamInfo>("set_visualization");
export const getStreamInfo = callable<[], StreamInfo>("get_stream_info");
