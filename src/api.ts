import { callable } from "@decky/api";

import type { ErrorInfo } from "./strings";

// The names of the options: see py_modules/streamhdr/options.json.
export type OptionName = "hdr_enabled" | "lsfg_enabled" | "upscale_enabled" | "paper_white" | "contrast" | "gamma" | "saturation";

// What is drawn over the screen to inspect HDR.
export type Visualization = "off" | "analysis" | "heatmap" | "heatmap_extended" | "heatmap_classic";

export interface WrapperStatus {
  client_found: boolean;
  wrapped: boolean;
  original_saved: boolean;
  shim_installed: boolean;
  enabled: boolean;
}

// Whether the plugin is in place: a stream that starts while it is "starting" does not get it.
// "safe" is the safe mode: the plugin does nothing until the user ends it.
export type PluginState = "starting" | "ready" | "error" | "safe";

// The stream that runs now, if any: "applied" has the plugin, "missed" started without it.
export type StreamState = "none" | "applied" | "missed";

export interface Status {
  plugin: PluginState;
  stream: StreamState;
  demo: boolean; // draw the panel in its demo state, for screenshots
  desktop?: boolean; // Desktop Mode: the plugin does nothing
  overlay_hotkey?: string; // the saved Controller Overlay button ("": none saved yet)
  hdr_enabled: boolean;
  hdr_active: boolean;
  lsfg_enabled: boolean;
  upscale_enabled: boolean;
  game?: { appid: string; name?: string } | null; // the game that is streamed now (the preview names it)
  game_profile?: boolean; // that game has color settings of its own
  lsfg_available: boolean; // frame generation is known to work
  lsfg_state: string; // "ready", or why not (see py_modules/streamhdr/lsfg.py)
  saturation: number;
  paper_white: number;
  contrast: number;
  gamma: number; // hundredths: 100 means 1.00
  wrapper: WrapperStatus;
  error: ErrorInfo | null;
  look_error: ErrorInfo | null;
  paper_white_error: ErrorInfo | null;
}

// What the running stream looks like; null where it is not known.
export interface StreamInfo {
  visualization: Visualization | null; // what is drawn over the screen now
  host_gamut: string | null; // of the video the host sends, e.g. "BT.2020 HDR"
  colorspace: "HDR10" | "sRGB" | null; // what the client's renderer was created with
  codec: string | null;
  size: string | null; // e.g. "1920x1200"
  peak: number | null; // nits
}

// Thin wrappers around backend methods defined in main.py.
export const getStatus = callable<[], Status>("get_status");
export const setOverlayHotkey = callable<[value: string], void>("set_overlay_hotkey");
export const setOverlayOpen = callable<[open: boolean], void>("set_overlay_open");
export const exitSafeMode = callable<[], Status>("exit_safe_mode");
export const reportSafeToast = callable<[how: string, seconds: number], void>("report_safe_toast");
export const setOption = callable<[name: OptionName, value: number | boolean], Status>("set_option");
export const setGameProfile = callable<[enabled: boolean], Status>("set_game_profile");
export const resetSettings = callable<[], Status>("reset_settings");
export const setVisualization = callable<[mode: Visualization], StreamInfo>("set_visualization");
export const getStreamInfo = callable<[], StreamInfo>("get_stream_info");
