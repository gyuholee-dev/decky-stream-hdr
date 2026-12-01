// What the panel shows for each combination of the plugin's state and the stream's state. This is the one
// place that decides it; the components only follow the result. (tests/test_view.py checks every combination.)
import type { PluginState, StreamState } from "./api";

export type NoticeKind = "starting" | "missedStarting" | "missedReady" | "streaming" | "safe";

export interface View {
  notice: NoticeKind | null; // the blue box under the header (errors have their own red boxes)
  lockAll: boolean; // everything is locked, HDR is shown off and the analysis tools are shut
  lockStreamFrozen: boolean; // only the options that cannot change during a stream are locked
  // For screenshots: drawn as an HDR stream with nothing locked and no boxes, whatever is really going on.
  // HDR is shown on, there is no frame generation row, and the badge and the stream's rows are shown.
  demo: boolean;
  // Safe mode: only its notice, the button that ends it and the info page; the options are not shown at all.
  safe: boolean;
}

const OPEN: View = { notice: null, lockAll: false, lockStreamFrozen: false, demo: false, safe: false };
const locked = (notice: NoticeKind): View => ({ ...OPEN, notice, lockAll: true });

export function panelView(plugin: PluginState, stream: StreamState, demo = false): View {
  if (demo) return { ...OPEN, demo: true };
  if (plugin === "safe") return { ...OPEN, notice: "safe", safe: true };
  // A stream that has the plugin is just a stream, whatever has happened to the plugin's files since.
  if (stream === "applied") return { ...OPEN, notice: "streaming", lockStreamFrozen: true };
  // With an error the controls stay usable: changing one is how the user tries again.
  if (plugin === "error") return OPEN;
  if (plugin === "starting") return locked(stream === "missed" ? "missedStarting" : "starting");
  return stream === "missed" ? locked("missedReady") : OPEN;
}
